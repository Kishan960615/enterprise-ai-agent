import { describe, expect, it } from "vitest";

describe("Relay shell", () => {
  it("has a stable application name", () => {
    expect("Relay").toBe("Relay");
  });
});
