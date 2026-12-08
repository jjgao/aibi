// The loader's reading of a mutation meta's variant_classification_filter, as cbioportal-core
// 47890bb's GeneticProfileReader (lines 349-362) gives it: a TrimmedProperties (getProperty
// trims) loaded from the meta's bytes, the value split at "," and each item trimmed. A dev tool
// for the oncology pack's tests (SPEC D456), never run by them or by CI: it writes the pinned
// table that tests/packs/onco/test_properties.py holds the pack's port to.
//
//   python tests/packs/onco/properties_corpus.py <records>    (from server/)
//   java fixtures/onco/properties/Probe.java <records> fixtures/onco/properties/jdk21.tsv
//
// <records> is the corpus, each case a 4-byte big-endian length and the meta file's bytes. Each
// case is read from its own stream, as the loader reads a FileInputStream (Properties.load over an
// InputStream reads ISO-8859-1 bytes through the same LineReader whatever the stream). The table
// holds, after its header, one line a run of equal outputs: the run's length, a tab, and "null"
// (no key), "EXC" (load threw IllegalArgumentException: a malformed backslash-u escape) or "SET<n>:" and the
// n distinct items sorted, joined by "|", each char outside U+0021..U+007E but space, and "\" and
// "|", written as a backslash, "u" and four hexadecimal digits.
import java.io.*;
import java.nio.file.*;
import java.security.MessageDigest;
import java.util.*;

public class Probe {
    static class TrimmedProperties extends Properties {
        @Override
        public String getProperty(String key) {
            String value = super.getProperty(key);
            return value == null ? null : value.trim();
        }
    }

    static String shown(String item) {
        StringBuilder out = new StringBuilder();
        for (char c : item.toCharArray()) {
            boolean plain = c == ' ' || (c > ' ' && c <= '~' && c != '\\' && c != '|');
            out.append(plain ? String.valueOf(c) : String.format("\\u%04x", (int) c));
        }
        return out.toString();
    }

    static String reading(byte[] meta) {
        try {
            Properties properties = new TrimmedProperties();
            properties.load(new ByteArrayInputStream(meta));
            String value = properties.getProperty("variant_classification_filter");
            if (value == null) {
                return "null";
            }
            TreeSet<String> items = new TreeSet<>();
            for (String item : value.split(",")) {
                items.add(shown(item.trim()));
            }
            return "SET" + items.size() + ":" + String.join("|", items);
        } catch (IllegalArgumentException e) {
            return "EXC";
        } catch (IOException e) {
            throw new UncheckedIOException(e);
        }
    }

    public static void main(String[] args) throws Exception {
        byte[] records = Files.readAllBytes(Paths.get(args[0]));
        String digest = HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(records));
        DataInputStream in = new DataInputStream(new ByteArrayInputStream(records));
        List<String> runs = new ArrayList<>();
        String last = null;
        int run = 0;
        int cases = 0;
        while (in.available() > 0) {
            byte[] meta = new byte[in.readInt()];
            in.readFully(meta);
            cases++;
            String found = reading(meta);
            if (found.equals(last)) {
                run++;
                continue;
            }
            if (last != null) {
                runs.add(run + "\t" + last);
            }
            last = found;
            run = 1;
        }
        if (last != null) {
            runs.add(run + "\t" + last);
        }
        try (PrintStream out = new PrintStream(new FileOutputStream(args[1]), true, "UTF-8")) {
            out.println("# java.util.Properties.load under JDK " + System.getProperty("java.version")
                + " (" + System.getProperty("java.vm.name") + ")");
            out.println("# corpus " + cases + " cases, sha256 " + digest);
            for (String line : runs) {
                out.println(line);
            }
        }
    }
}
