import { expect, test } from "./fixture";
import {
  createManualCase,
  expectAccessibleInBothThemes,
  openCase,
  signInAs,
} from "./helpers";

test("investigation timeline merges recorded activity and names its clock", async ({
  page,
  authority,
}) => {
  const title = await createManualCase(authority);
  await signInAs(page, "analyst");
  await openCase(page, title);
  const timeline = page.getByRole("region", { name: "Investigation timeline" });
  await expect(timeline).toBeVisible();
  await timeline
    .getByRole("button", { name: "Show timeline", exact: true })
    .click();
  await expect(
    timeline.getByText("Investigation created", { exact: true }),
  ).toBeVisible();
  await expect(timeline.getByText("Server record time").first()).toBeVisible();
  // The existing panels stay.
  await expect(
    page.getByRole("region", { name: "Human action history" }),
  ).toBeVisible();
  await expect(
    page.getByRole("region", { name: "Investigation notes" }),
  ).toBeVisible();
  await expectAccessibleInBothThemes(page);
});
