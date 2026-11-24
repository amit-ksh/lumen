import { readFileSync } from "node:fs";
import AxeBuilder from "@axe-core/playwright";
import {
  actorFor,
  captureJson,
  expect,
  openSignIn,
  settleAnimations,
  test,
  type Page,
} from "./fixture";

const { workspace } = JSON.parse(
  readFileSync(process.env.MEDIGUARD_E2E_CREDENTIALS!, "utf8"),
) as { workspace: string };
const incidents = "/api/v1/incidents";
const consent = "I approve this decision for the reviewed investigation.";

async function signIn(page: Page, role: "admin" | "analyst" | "viewer") {
  const actor = await actorFor(page, role);
  await openSignIn(page);
  await page.getByLabel("Workspace", { exact: true }).fill(workspace);
  await page.getByLabel("Username", { exact: true }).fill(actor.username);
  await page.getByLabel("Password", { exact: true }).fill(actor.password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Overview", exact: true }),
  ).toBeVisible();
}

async function navigate(page: Page, name: string) {
  await page
    .getByRole("navigation", { name: "Main navigation" })
    .getByRole("button", { name, exact: true })
    .click();
}

async function create(page: Page, title: string) {
  await navigate(page, "Incidents");
  await page
    .getByRole("button", { name: "Create manual investigation", exact: true })
    .click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Investigation title", { exact: true }).fill(title);
  await dialog
    .getByLabel("Human investigation summary", { exact: true })
    .fill("Fictional lab metadata for administrator hold review.");
  const created = await captureJson(
    page,
    "POST",
    (url) => url.pathname === incidents,
    () =>
      dialog
        .getByRole("button", { name: "Save human action", exact: true })
        .click(),
  );
  expect(created.status).toBe(200);
  await expect(
    page.getByRole("heading", { name: title, exact: true }),
  ).toBeVisible();
  return (
    incidents +
    "/" +
    (created.body as { incident_id: string }).incident_id +
    "/retention-hold"
  );
}

function holds(page: Page) {
  return page.getByRole("region", {
    name: "Investigation retention hold",
    exact: true,
  });
}

async function openDecision(page: Page, decision: "Place" | "Release") {
  await holds(page)
    .getByRole("button", {
      name: `Review ${decision.toLowerCase()} hold`,
      exact: true,
    })
    .click();
  const dialog = page.getByRole("dialog", {
    name: `${decision} investigation hold`,
    exact: true,
  });
  await expect(dialog).toBeVisible();
  return dialog;
}

async function checkA11y(page: Page) {
  await settleAnimations(page);
  expect(
    (await new AxeBuilder({ page }).analyze()).violations.map(({ id }) => id),
  ).toEqual([]);
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
}

test("administrator hold controls require approval and track the resolution and release clocks", async ({
  page,
}, info) => {
  await signIn(page, "admin");
  const path = await create(page, "Fictional hold and release case");
  let writes = 0;
  await page.route(
    (url) => url.pathname === path,
    async (route) => {
      if (route.request().method() === "PATCH") writes++;
      await route.continue();
    },
  );
  await expect(
    holds(page).getByText("No hold recorded", { exact: true }),
  ).toBeVisible();
  await checkA11y(page);
  const refresh = await holds(page)
    .getByRole("button", { name: "Refresh investigation", exact: true })
    .boundingBox();
  const review = await holds(page)
    .getByRole("button", { name: "Review place hold", exact: true })
    .boundingBox();
  const reference = await holds(page)
    .getByLabel("Hold operation reference", { exact: true })
    .boundingBox();
  const lookup = await holds(page)
    .getByRole("button", { name: "Look up hold receipt", exact: true })
    .boundingBox();
  expect(refresh && review && reference && lookup).toBeTruthy();
  if (info.project.name === "desktop") {
    expect(review!.x - (refresh!.x + refresh!.width)).toBeGreaterThanOrEqual(8);
    expect(
      Math.abs(lookup!.y + lookup!.height - reference!.y - reference!.height),
    ).toBeLessThanOrEqual(1);
  } else {
    expect(review!.y - (refresh!.y + refresh!.height)).toBeGreaterThanOrEqual(
      8,
    );
  }
  await holds(page).screenshot({ path: info.outputPath("hold-panel.png") });
  const initial = await openDecision(page, "Place");
  await expect(
    initial.getByText("Fictional hold and release case", { exact: true }),
  ).toBeVisible();
  await checkA11y(page);
  await expect(
    initial.getByRole("button", { name: "Place hold", exact: true }),
  ).toBeInViewport();
  await initial.screenshot({ path: info.outputPath("hold-approval.png") });
  await page.keyboard.press("Escape");
  await expect(initial).toBeHidden();
  await expect(
    holds(page).getByRole("button", { name: "Review place hold", exact: true }),
  ).toBeFocused();
  const dialog = await openDecision(page, "Place");
  await dialog.getByRole("button", { name: "Place hold", exact: true }).click();
  expect(writes).toBe(0);
  await dialog.getByLabel(consent, { exact: true }).check();
  await dialog.getByRole("button", { name: "Place hold", exact: true }).click();
  await expect(
    holds(page).getByText("Hold active", { exact: true }),
  ).toBeVisible();
  await expect(
    holds(page).getByRole("heading", {
      name: "Hold decision receipt",
      exact: true,
    }),
  ).toBeFocused();

  await page
    .getByRole("button", { name: "Resolve investigation", exact: true })
    .click();
  const resolution = page.getByRole("dialog");
  await resolution
    .getByLabel("Reason for resolution", { exact: true })
    .fill("Human review of fictional evidence is complete.");
  await resolution
    .getByRole("button", { name: "Save human action", exact: true })
    .click();
  await expect(
    page.getByText("Human version 2", { exact: true }),
  ).toBeVisible();
  await expect(
    holds(page).getByText("Age basis unavailable while held.", { exact: true }),
  ).toBeVisible();

  const release = await openDecision(page, "Release");
  await release.getByLabel(consent, { exact: true }).check();
  await release
    .getByRole("button", { name: "Release hold", exact: true })
    .click();
  await expect(
    holds(page).getByText("Hold released", { exact: true }),
  ).toBeVisible();
  expect(writes).toBe(2);
  const saved = await page.request.get(path + "?kind=manual");
  expect(saved.status()).toBe(200);
  const state = await saved.json();
  expect(state.hold_version).toBe(2);
  expect(state.investigation_version).toBe(2);
  expect(state.retention_age_basis_at).toEqual(state.latest_change.changed_at);
  await expect(
    holds(page).locator("time").filter({ hasText: /UTC/ }).first(),
  ).toBeVisible();
});

test("lost hold response reconciles by the original receipt without a second write", async ({
  page,
}, info) => {
  await signIn(page, "admin");
  const title =
    "Fictional ambiguous hold case " +
    info.project.name +
    " " +
    info.repeatEachIndex;
  const path = await create(page, title);
  let decision: string | undefined;
  let writes = 0;
  let firstReceiptUnavailable = false;
  const receiptPath = (url: URL) =>
    url.pathname.startsWith(path + "/operations/");
  await page.route(receiptPath, async (route) => {
    expect(new URL(route.request().url()).pathname).toEqual(
      path + "/operations/" + decision,
    );
    if (!firstReceiptUnavailable) {
      firstReceiptUnavailable = true;
      await route.abort("failed");
    } else {
      await route.continue();
    }
  });
  await page.route(
    (url) => url.pathname === path,
    async (route) => {
      if (route.request().method() !== "PATCH") return route.continue();
      writes++;
      const upstream = await route.fetch({ maxRetries: 0, maxRedirects: 0 });
      expect(upstream.status()).toBe(200);
      decision = (await upstream.json()).operation_id as string;
      await route.abort("failed");
    },
  );
  const dialog = await openDecision(page, "Place");
  await dialog.getByLabel(consent, { exact: true }).check();
  await dialog.getByRole("button", { name: "Place hold", exact: true }).click();
  await expect(
    dialog.getByText("The response was not confirmed.", { exact: true }),
  ).toBeVisible();
  await dialog
    .getByRole("button", { name: "Close and review records", exact: true })
    .click();
  const receipt = holds(page).getByRole("heading", {
    name: "Hold decision receipt",
    exact: true,
  });
  await expect(receipt).toBeFocused();
  await expect(
    holds(page).getByText("Information is unavailable", { exact: true }),
  ).toBeVisible();
  await expect(
    holds(page).getByRole("button", {
      name: "Review release hold",
      exact: true,
    }),
  ).toBeDisabled();
  expect(decision).toBeDefined();
  await expect(
    holds(page).getByText(decision!, { exact: true }).first(),
  ).toBeVisible();
  expect(writes).toBe(1);
  expect(firstReceiptUnavailable).toBe(true);
  await navigate(page, "Overview");
  await navigate(page, "Incidents");
  await page
    .getByRole("button", {
      name: "Review investigation: " + title,
      exact: true,
    })
    .click();
  await expect(
    holds(page).getByText("Hold active", { exact: true }),
  ).toBeVisible();
  await expect(receipt).toBeVisible();
  await expect(holds(page).getByText("Placed", { exact: true })).toBeVisible();
  await expect(
    holds(page).getByRole("button", {
      name: "Review release hold",
      exact: true,
    }),
  ).toBeEnabled();
  await holds(page)
    .getByLabel("Hold operation reference", { exact: true })
    .fill(decision!);
  const lookup = await captureJson(
    page,
    "GET",
    (url) => url.pathname === path + "/operations/" + decision,
    () =>
      holds(page)
        .getByRole("button", { name: "Look up hold receipt", exact: true })
        .click(),
  );
  expect(lookup.status).toBe(200);
  expect(lookup.body).toMatchObject({
    operation_id: decision,
    held: true,
    version: 1,
  });
  await expect(receipt).toBeFocused();
  expect(writes).toBe(1);
});

test("investigation hold review is unavailable to analyst and viewer roles", async ({
  page,
}, info) => {
  await signIn(page, "analyst");
  const title = "Fictional role-scoped hold case " + info.project.name;
  const path = await create(page, title);
  let reads = 0;
  await page.route(
    (url) => url.pathname === path,
    async (route) => {
      reads++;
      await route.continue();
    },
  );
  await expect(
    page.getByRole("button", {
      name: "Review investigation retirement",
      exact: true,
    }),
  ).toHaveCount(0);
  expect(
    (
      await page.request.get(
        path.replace("/retention-hold", "/retention-expiry") + "?kind=manual",
      )
    ).status(),
  ).toBe(403);
  await expect(holds(page)).toHaveCount(0);
  expect((await page.request.get(path + "?kind=manual")).status()).toBe(403);
  await page.getByRole("button", { name: "Sign out", exact: true }).click();
  await signIn(page, "viewer");
  await navigate(page, "Incidents");
  await page
    .getByRole("button", {
      name: "Review investigation: " + title,
      exact: true,
    })
    .click();
  await expect(
    page.getByRole("heading", { name: title, exact: true }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", {
      name: "Review investigation retirement",
      exact: true,
    }),
  ).toHaveCount(0);
  expect(
    (
      await page.request.get(
        path.replace("/retention-hold", "/retention-expiry") + "?kind=manual",
      )
    ).status(),
  ).toBe(403);
  await expect(holds(page)).toHaveCount(0);
  expect((await page.request.get(path + "?kind=manual")).status()).toBe(403);
  expect(reads).toBe(0);
});

test("a missing receipt allows one explicitly approved exact retry", async ({
  page,
}) => {
  await signIn(page, "admin");
  const path = await create(page, "Fictional undelivered hold case");
  const intents: unknown[] = [];
  await page.route(
    (url) => url.pathname === path,
    async (route) => {
      if (route.request().method() !== "PATCH") return route.continue();
      intents.push(route.request().postDataJSON());
      if (intents.length === 1) await route.abort("failed");
      else await route.continue();
    },
  );
  const original = await openDecision(page, "Place");
  await original.getByLabel(consent, { exact: true }).check();
  await original
    .getByRole("button", { name: "Place hold", exact: true })
    .click();
  await expect(
    original.getByText("The response was not confirmed.", { exact: true }),
  ).toBeVisible();
  await original
    .getByRole("button", { name: "Close and review records", exact: true })
    .click();
  await expect(
    holds(page).getByText(
      "A receipt has yet to be recorded for this reference.",
      { exact: true },
    ),
  ).toBeVisible();
  await expect(
    holds(page).getByRole("button", { name: "Review place hold", exact: true }),
  ).toBeDisabled();
  expect(intents).toHaveLength(1);
  await holds(page)
    .getByRole("button", { name: "Review original hold decision", exact: true })
    .click();
  const retry = page.getByRole("dialog", {
    name: "Place investigation hold",
    exact: true,
  });
  await expect(retry.getByLabel(consent, { exact: true })).not.toBeChecked();
  await retry.getByLabel(consent, { exact: true }).check();
  await retry.getByRole("button", { name: "Place hold", exact: true }).click();
  await expect(
    holds(page).getByText("Hold active", { exact: true }),
  ).toBeVisible();
  await expect(
    holds(page).getByRole("heading", {
      name: "Hold decision receipt",
      exact: true,
    }),
  ).toBeFocused();
  expect(intents).toHaveLength(2);
  expect(intents[1]).toEqual(intents[0]);
  const stored = await page.request.get(path + "?kind=manual");
  expect(stored.status()).toBe(200);
  expect((await stored.json()).hold_version).toBe(1);
});

test("a concurrent human revision requires a fresh hold review", async ({
  page,
  authority,
}) => {
  await signIn(page, "admin");
  const path = await create(page, "Fictional stale hold review case");
  const dialog = await openDecision(page, "Place");
  const advanced = await authority.client.post(
    path.replace("/retention-hold", "/notes?kind=manual"),
    {
      headers: {
        Origin: "http://127.0.0.1:3100",
        "X-CSRF-Token": authority.csrf,
      },
      data: {
        operation_id: crypto.randomUUID(),
        expected_version: 1,
        body: "A separate administrator reviewed this fictional case.",
      },
    },
  );
  expect(advanced.status()).toBe(200);
  await dialog.getByLabel(consent, { exact: true }).check();
  const rejected = await captureJson(
    page,
    "PATCH",
    (url) => url.pathname === path,
    () =>
      dialog.getByRole("button", { name: "Place hold", exact: true }).click(),
  );
  expect(rejected.status).toBe(409);
  await expect(
    dialog.getByText("The change was not accepted.", { exact: true }),
  ).toBeVisible();
  await dialog
    .getByRole("button", { name: "Close and review records", exact: true })
    .click();
  await expect(
    holds(page).getByRole("button", { name: "Review place hold", exact: true }),
  ).toBeDisabled();
  await holds(page)
    .getByRole("button", { name: "Refresh investigation", exact: true })
    .click();
  await expect(
    page.getByText("Human version 2", { exact: true }),
  ).toBeVisible();
  const refreshed = await openDecision(page, "Place");
  await expect(
    refreshed.getByLabel(consent, { exact: true }),
  ).not.toBeChecked();
  await refreshed.getByLabel(consent, { exact: true }).check();
  const accepted = await captureJson(
    page,
    "PATCH",
    (url) => url.pathname === path,
    () =>
      refreshed
        .getByRole("button", { name: "Place hold", exact: true })
        .click(),
  );
  expect(accepted.status).toBe(200);
  expect(accepted.body).toMatchObject({
    investigation_version: 2,
    version: 1,
    held: true,
  });
  await expect(
    holds(page).getByText("Hold active", { exact: true }),
  ).toBeVisible();
  await page
    .getByRole("button", {
      name: "Review investigation retirement",
      exact: true,
    })
    .click();
  await expect(
    page.getByRole("heading", { name: "Protected by an active hold" }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Review content removal" }),
  ).toHaveCount(0);
});

test("network and sensor investigations review the matching typed hold", async ({
  page,
}) => {
  await signIn(page, "admin");
  await navigate(page, "Incidents");
  for (const kind of ["network", "sensor"] as const) {
    await page
      .getByRole("combobox", { name: "Record type", exact: true })
      .selectOption(kind);
    await page.getByRole("button", { name: /^Apply / }).click();
    const response = await page.request.get(incidents + "?kind=" + kind);
    expect(response.status()).toBe(200);
    const first = (await response.json()).items[0] as {
      id: string;
      title: string;
    };
    const holdResponse = page.waitForResponse((candidate) => {
      const url = new URL(candidate.url());
      return (
        candidate.request().method() === "GET" &&
        url.pathname === incidents + "/" + first.id + "/retention-hold" &&
        url.searchParams.get("kind") === kind &&
        candidate.status() === 200
      );
    });
    await page
      .getByRole("button", {
        name: "Review investigation: " + first.title,
        exact: true,
      })
      .first()
      .click();
    await holdResponse;
    await expect(
      holds(page).getByText("No hold recorded", { exact: true }),
    ).toBeVisible();
    const review = await openDecision(page, "Place");
    await expect(review.getByText(first.title, { exact: true })).toBeVisible();
    await page.keyboard.press("Escape");
    await page
      .getByRole("button", { name: "Back to investigations", exact: true })
      .click();
  }
});
