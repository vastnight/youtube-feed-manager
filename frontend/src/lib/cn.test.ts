import { cn } from "./cn";

test("cn skips falsy parts", () => {
  expect(cn("a", false, null, "b", undefined)).toBe("a b");
});
