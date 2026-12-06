import { describe, expect, it } from "vitest";

import {
  sanitizeTalentDescription,
  talentPointVariants,
} from "./description";

describe("sanitizeTalentDescription", () => {
  it("keeps paragraph markup, talent-point classes, and a safe colour", () => {
    const safe = sanitizeTalentDescription(
      '<p>Does <span class="talent-point talent-point-3" style="color: #e8c26a">42</span> damage.</p>',
    );

    expect(safe).toContain("<p>");
    expect(safe).toContain('class="talent-point talent-point-3"');
    expect(safe).toMatch(/style="color:\s*[^";]+;?"/);
    expect(safe).toContain("42");
  });

  it("keeps the advanced-display point group and its tooltip", () => {
    const safe = sanitizeTalentDescription(
      '<p>Does <acronym class="talent-points" title="Values for&#10;talent levels 1-5&#10;talent mastery 1.30"><span class="talent-point talent-point-2">42</span>, <span class="talent-point talent-point-3">51</span></acronym> damage.</p>',
    );

    expect(safe).toContain("<acronym");
    expect(safe).toContain('class="talent-points"');
    expect(safe).toContain(
      'title="Values for\ntalent levels 1-5\ntalent mastery 1.30"',
    );
    expect(safe).toContain('class="talent-point talent-point-3"');
  });

  it("strips scripts, event handlers, links, and unknown classes", () => {
    const safe = sanitizeTalentDescription(
      '<p onclick="steal()">Hi <span class="talent-point-9 evil">there</span></p><script>alert(1)</script><a href="javascript:alert(1)">link</a><img src="x" onerror="alert(1)">',
    );

    expect(safe).not.toContain("<script");
    expect(safe).not.toContain("onclick");
    expect(safe).not.toContain("evil");
    expect(safe).not.toContain("href");
    expect(safe).not.toContain("<img");
    expect(safe).toContain("Hi");
    expect(safe).toContain("there");
  });

  it("drops unsafe style declarations and keeps only colour", () => {
    const safe = sanitizeTalentDescription(
      '<span style="color: red; background: url(javascript:alert(1)); position: fixed">x</span>',
    );

    expect(safe).toMatch(/style="color:\s*[^";]+;?"/);
    expect(safe).not.toContain("url(");
    expect(safe).not.toContain("position");
    expect(safe).not.toContain("background");
  });

  it("returns an empty string for empty input", () => {
    expect(sanitizeTalentDescription("")).toBe("");
  });
});

describe("talentPointVariants", () => {
  it("lists the point variants present in rendered HTML in order", () => {
    expect(
      talentPointVariants(
        '<span class="talent-point talent-point-5">a</span><span class="talent-point talent-point-2">b</span>',
      ),
    ).toEqual([2, 5]);
    expect(talentPointVariants("<p>plain</p>")).toEqual([]);
  });
});
