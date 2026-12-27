/**
 * A `.zip` and an `.xlsx` made here, of synthetic texts, for the imports of the end-to-end suite: their members
 * stored, not compressed, and the smallest workbook that a reader takes.
 */
import { crc32 } from "node:zlib";

/** An archive of these members, in this order. */
export function zipOf(members: Readonly<Record<string, string | Buffer>>): Buffer {
  const parts: Buffer[] = [];
  const listed: Buffer[] = [];
  let at = 0;
  for (const [name, content] of Object.entries(members)) {
    const bytes = Buffer.from(content);
    const named = Buffer.from(name, "utf8");
    // What the member's own head and the archive's list of it both hold: version, UTF-8 names, stored, a date.
    const held = Buffer.alloc(26);
    held.writeUInt16LE(20, 0);
    held.writeUInt16LE(0x0800, 2);
    held.writeUInt16LE(0x21, 8);
    held.writeUInt32LE(crc32(bytes), 10);
    held.writeUInt32LE(bytes.length, 14);
    held.writeUInt32LE(bytes.length, 18);
    held.writeUInt16LE(named.length, 22);
    parts.push(Buffer.from("PK\u0003\u0004", "latin1"), held, named, bytes);
    const rest = Buffer.alloc(14);
    rest.writeUInt32LE(at, 10);
    listed.push(Buffer.from("PK\u0001\u0002\u0014\u0000", "latin1"), held, rest, named);
    at += 30 + named.length + bytes.length;
  }
  const list = Buffer.concat(listed);
  const end = Buffer.alloc(18);
  end.writeUInt16LE(listed.length / 4, 4);
  end.writeUInt16LE(listed.length / 4, 6);
  end.writeUInt32LE(list.length, 8);
  end.writeUInt32LE(at, 12);
  return Buffer.concat([...parts, list, Buffer.from("PK\u0005\u0006", "latin1"), end]);
}

/** A sheet: its rows of texts; hidden, or with a hidden row or column (counted from 1). */
export interface Sheet {
  readonly rows: readonly (readonly string[])[];
  readonly hidden?: boolean;
  readonly hiddenRow?: number;
  readonly hiddenColumn?: number;
}

/** A workbook of these sheets. The names and texts are the tests' own, with nothing to escape. */
export function workbookOf(sheets: Readonly<Record<string, Sheet>>): Buffer {
  const MAIN = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"';
  const OFFICE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships";
  const PACKAGE = "http://schemas.openxmlformats.org/package/2006";
  const HEAD = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>';
  const entries = Object.entries(sheets);
  const sheetOf = ({ rows, hiddenRow, hiddenColumn }: Sheet): string => {
    const columns = hiddenColumn === undefined ? "" : `<cols><col min="${String(hiddenColumn)}" max="${String(hiddenColumn)}" width="9" hidden="1"/></cols>`;
    const cells = rows.map((row, down) => {
      const line = String(down + 1);
      const texts = row.map((text, across) => `<c r="${String.fromCharCode(65 + across)}${line}" t="inlineStr"><is><t>${text}</t></is></c>`).join("");
      return `<row r="${line}"${hiddenRow === down + 1 ? ' hidden="1"' : ""}>${texts}</row>`;
    });
    return `${HEAD}<worksheet ${MAIN}>${columns}<sheetData>${cells.join("")}</sheetData></worksheet>`;
  };
  const numbered = (each: (name: string, sheet: Sheet, number: string) => string): string => entries.map(([name, sheet], index) => each(name, sheet, String(index + 1))).join("");
  return zipOf({
    "[Content_Types].xml": `${HEAD}<Types xmlns="${PACKAGE}/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>${numbered((_name, _sheet, number) => `<Override PartName="/xl/worksheets/sheet${number}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>`)}</Types>`,
    "_rels/.rels": `${HEAD}<Relationships xmlns="${PACKAGE}/relationships"><Relationship Id="rId1" Type="${OFFICE}/officeDocument" Target="xl/workbook.xml"/></Relationships>`,
    "xl/workbook.xml": `${HEAD}<workbook ${MAIN} xmlns:r="${OFFICE}"><sheets>${numbered((name, sheet, number) => `<sheet name="${name}" sheetId="${number}"${sheet.hidden === true ? ' state="hidden"' : ""} r:id="rId${number}"/>`)}</sheets></workbook>`,
    "xl/_rels/workbook.xml.rels": `${HEAD}<Relationships xmlns="${PACKAGE}/relationships">${numbered((_name, _sheet, number) => `<Relationship Id="rId${number}" Type="${OFFICE}/worksheet" Target="worksheets/sheet${number}.xml"/>`)}</Relationships>`,
    ...Object.fromEntries(entries.map(([, sheet], index) => [`xl/worksheets/sheet${String(index + 1)}.xml`, sheetOf(sheet)])),
  });
}
