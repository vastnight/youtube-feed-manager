import { parseAnswer } from "./chatLinks";

test("builds links only from valid ids", () => {
  const ch = "UC" + "a".repeat(22);
  const parts = parseAnswer(`Try [[channel:${ch}|Low Orbit]] or [[video:bad|<script>]].`);
  expect(parts).toEqual([
    { kind: "text", text: "Try " },
    { kind: "channel", id: ch, label: "Low Orbit" },
    { kind: "text", text: " or " },
    { kind: "text", text: "<script>" },
    { kind: "text", text: "." },
  ]);
});
