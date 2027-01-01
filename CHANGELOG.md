# MCCalculator changelog

Versions follow **Vrelease.major.minor**. The first number marks a release
milestone, the second a major upgrade or significant fix, and the third a
minor improvement or bug fix. When a number increases, those to its right
reset to zero.

Dates below are commit dates, not necessarily publication dates. Changes
made without a version bump are grouped under the version in the code.

## V0.17.1

- Replace installer buttons with a status banner for unsupported or unlinked packs.
- Bundle Connect V0.9.0 with a craftable, directional AE Bridge, graphite and
  amber textures, and a front indicator showing ME network status.

## V0.17.0

- Keep live planning on a cached blueprint across stock updates and restarts.
- Add Reoptimise to choose routes against current ME stock on demand.
- Rebuild after relevant recipe changes without interrupting unrelated plans.

## V0.16.2

- Reuse compatible V0.16.1 cached plans and preview current-stock quantities
  before exact route and timing verification. Reuse live dependency graphs
  and skip searches for stock changes proven not to change the winner.

## V0.16.1

- Reduce route search and scheduling work for large production chains.
  Include stored intermediates in route bounds. Use NumPy when available
  for large deadline streams, retaining the exact Python fallback.

## V0.16.0

- Bundle Connect V0.8.0. Oversized snapshots fail without dropping the live session.
- Monitor target stock with timed refreshes, current shortfalls and estimated
  remaining time. Pause on disconnect and resume with a fresh snapshot.

## V0.15.0

- Bundle Connect V0.7.0 with read-only AE2 pattern discovery, desktop review,
  machine assignment and duplicate-safe bulk approval.
- Add per-profile standalone mode without removing links or imported recipes.

## V0.14.0

- Bundle Connect V0.6.0 with on-demand, read-only single-player AE2 inventory.
- Search stored items and fluids. Show 2B+ above two billion without truncating stock.
- Plan target stock or additional production using fresh ME quantities across
  shared ingredients, route selection, batch sizes and production timing.

## V0.13.0

- Bundle Connect V0.5.0 with a channel-free AE Bridge (1 AE/t).
- Show the inspected Bridge's ME status in the desktop connection indicator.

## V0.12.2

- Bundle Connect V0.4.2. Craft one MCCalc Remote with one iron ingot above one paper.

## V0.12.1

- Bundle Connect V0.4.1 with a smartphone model and texture for the MCCalc Remote.

## V0.12.0 | 2026-12-31

- Bundle Connect V0.4.0. Save explicitly approved Remote recipes to the
  active linked profile over a local connection. Show connection status,
  reject duplicates, protect desktop drafts and refresh the recipe list.
  No offline queue or automatic replay.

## V0.11.7 | 2026-12-31

- Bundle Connect V0.3.0 with independently scrolling Remote grids, manual
  process selection, quantities, chances, reusable inputs and route settings.

## V0.11.6 | 2026-12-31

- Bundle Connect V0.2.0 for offline install and update. The Remote previews
  JEI recipes, alternatives, machine suggestions and consolidated quantities.
  Approval is session-only. Desktop transfer and AE2 remain pending.

## V0.11.5 | 2026-12-31

- Added Update and Uninstall beside Install for linked Forge instances.
  Keep a backup of the old Connect JAR and restore it if installation fails.

## V0.11.4 | 2026-12-31

- Disable installation for missing or unsupported instances and check for
  existing Connect builds, including renamed JARs, before confirmation.

## V0.11.3 | 2026-12-31

- Install the bundled Connect V0.1.1 JAR offline from the active profile.
  Check the platform and destination before installation and prevent duplicates.

## V0.11.2 | 2026-12-31

- Prevent duplicate recipe saves within a profile, including edits that would
  duplicate another route. Inspect the saved recipe without losing the draft.

## V0.11.1 | 2026-12-31

- Remember a local CurseForge instance per profile. Reopen the connection
  to rescan, replace or remove the link, including when the folder has moved.

## V0.11.0 | 2026-12-31

- Added a read-only CurseForge instance preview for Minecraft, loader,
  JEI and AE2 versions under Profile.

## V0.10.1 | 2026-12-31

- Reuse exact ingredient totals when comparing partial routes and defer
  building detailed results until a route is complete.
- Group repeated machine deadlines into cycles when batch rounding and
  available slots permit. Otherwise retain individual event scheduling.

## V0.10.0 | 2026-12-31

- Schedule large independent machine workloads in separate processes.
- Added an adaptive worker limit, a single-process option and a serial
  fallback if workers cannot start.

## V0.9.0 | 2026-12-26

- Added persistent per-profile caching for production plans, ingredient demand
  and machine schedules. Relevant changes trigger whole-chain route checks.
- Added Clear cache for the active profile. Recipes are not affected.

## V0.8.1 | 2026-12-25

- Reduced calculation time for large production chains by reusing recipe inputs
  and grouping repeated machine cycles while preserving staggered start times.

## V0.8.0 | 2026-12-25

- Added Guaranteed and Chance output modes with per-recipe percentages.
  Chance-based plans estimate whole attempts, ingredients and time. Existing
  recipes remain guaranteed until edited.

## V0.7.3 | 2026-12-25

- Removed blank lines between entries in **Route choices**.

## V0.7.2 | 2026-12-25

- Reduced calculation time for large production chains. The optimiser now
  schedules the winning plan and ties instead of every provisional winner.
- Repeating production runs use exact integer units and compressed schedules
  where capacity permits. Conflicting requests use the event scheduler.

## V0.7.1 | 2026-12-25

- Renaming a selected machine now updates its assigned recipes in the active
  profile instead of creating a second machine. Use **New** for a separate machine.
- **Delete machine** removes the machine and clears its assignments without
  deleting recipes. **Clear settings** resets timing and capacity only.

## V0.7.0 | 2026-12-25

### Added

- Right-click menus for recipes, missing materials, ingredient rows,
  production tables and the supply chain.
- Reverse ingredient lookup, direct route and base-material controls, and
  ingredient insertion and reordering.
- Copy full quantities, item names and tab-separated production tables.

## V0.6.2 | 2026-12-25

### Added

- The recipe editor offers Save, Discard or Cancel before replacing unsaved
  edits, switching profiles or closing the app. Failed saves keep the draft
  open in its original profile.

## V0.6.1 | 2026-12-25

### Fixed

- Saving a recipe or returning focus to the recipe browser no longer changes
  the desired production item to the first entry. Deliberately selecting a
  recipe still updates the target.
- Reopening the desired item dropdown scrolls to the selected material.

## V0.6.0 | 2026-12-25

### Changed

- Replaced Tkinter with PySide6. The new interface uses a charcoal and gold
  theme, resizable panels, alternating table rows and colour-coded results.
- Added the version to the application header and made completion time
  visible above the production results.
- Updated the Windows launcher to look for Python with Qt installed.
  **Upgrade note:** install PySide6 Essentials on each computer with
  `py -m pip install -r requirements.txt`. Existing profile files still work.

## V0.5.3

### 2026-12-25 | Factory planning and profile protection

- Combined demand across branches before rounding up to whole crafts.
  Leftover items and fluids appear as surplus for the current plan only.
- Added whole-chain optimisation with one route per material. The search
  honours preferred routes, rejects cycles and favours complete chains.
  It then minimises raw inputs, surplus, craft count and completion time,
  in that order. Cancelled searches distinguish the best plan found from
  a proven optimum.
- Added continuous ingredient feeding. Suppliers can feed downstream
  machines as soon as a batch finishes, assuming zero transfer delay.
- Added autocomplete, recipe search by output, ingredient or machine, and
  status filters. Double-clicking a missing recipe starts a new entry with
  its name and unit filled in.
- Added verified saves, local backups and interrupted-save recovery.
  Protected against overwriting changed files and opening damaged profiles
  for editing. Renaming a profile no longer leaves a duplicate behind.

### 2026-06-08 | Machine timing

- Gave each process dedicated crafting capacity so recipes using the same
  machine type can run independently. Simultaneous slots now determine how
  many crafts a process can run at once.
- Changed time estimates from jobs grouped by machine to craft counts and
  finish times for individual processes.

### 2026-06-06 | First recorded desktop version

The first application snapshot in Git already identified itself as V0.5.3.
It included:

- A standalone Python and Tkinter calculator with a Windows launcher,
  user-defined modpack profiles and individual JSON recipe files.
- A scrollable recipe editor, alternative and preferred routes, base
  materials, reusable ingredients, and fluid quantities in B and mB.
- Whole-batch calculations, raw requirements, crafting workloads, route
  comparisons and dependency-based time estimates in Minecraft ticks.

## Before Git | Undated

MCCalculator began as an HTML, CSS and JavaScript prototype for planning
modded Minecraft production chains. It moved to a standalone Python desktop
application so profiles and recipes could travel with the project folder.
The browser interface was retired before the first recorded desktop version.
No earlier version numbers or exact dates are confirmed.
