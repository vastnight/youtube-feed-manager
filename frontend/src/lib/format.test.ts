import { duration, videoUrl } from "./format";

test("duration", () => {
  expect(duration(59)).toBe("0:59");
  expect(duration(3723)).toBe("1:02:03");
});

test("urls only from valid ids", () => {
  expect(videoUrl("abcdefghijk")).toBe("https://www.youtube.com/watch?v=abcdefghijk");
  expect(videoUrl("javascript:alert(1)")).toBeNull();
});
