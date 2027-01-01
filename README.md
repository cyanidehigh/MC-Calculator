# MCCalculator V0.17.1

[Changelog and version history](CHANGELOG.md)

MCCalculator is a portable desktop production-chain calculator for modded Minecraft.

It is built for packs where recipes, machines, passive resource generation, alternate routes, and reusable crafting items can make spreadsheet planning painful. The app lets you enter recipes by hand, group them by modpack profile, and calculate what is needed to make a chosen amount of an item.

## Windows quick start

Download **MCCalculator-0.17.1-Windows-x64.zip** from the GitHub release
assets, extract the entire folder somewhere writable, and double-click
**MCCalculator.exe**. No Python installation is needed for the portable ZIP.
Keep the supporting folders next to the executable. Start with a new profile
or bring your existing `profile` folder across while the app is closed.
Minecraft and Connect are optional.

## Running from source

GitHub's **Code > Download ZIP** contains the source, not the portable app.

- Windows
- Python 3.10 or newer
- PySide6 Essentials (Qt for Python)
- NumPy for faster large production schedules (optional at runtime)

On each new computer, open a terminal in the project folder and install
the dependencies once:

```text
py -m pip install -r requirements.txt
```

Then double-click:

```text
launch.bat
```

The launcher checks for an interpreter with PySide6 installed. If you
use `python` instead of `py`, use it for the install command as well.

You can also run it manually:

```text
python desktop_app.py
```

## Portable Storage

The app stores all profile and recipe data inside the project folder:

```text
profile/
  <profile name>/
    profile.json
    <recipe files>.json
```

This means the whole folder can be moved to another drive or computer. Keep these together:

- `desktop_app.py`
- `plan_cache.py`
- `qt_ui.py`
- `tether.py`
- `me_patterns.py`
- `requirements.txt`
- `launch.bat`
- `profile/`
- `companion-mods/` for optional offline installation
- `assets/` if you want the logo

## Modpack Detection

Under Profile, choose **Link modpack** and select a CurseForge instance
folder or its mods folder. This optional preview reads Minecraft and loader
metadata and recognises conventional JEI and AE2 JAR filenames. Renamed
files may not be recognised. A planned platform is not a compatibility
guarantee. Confirm with **Link** to remember the folder for this profile.
The path stays in local user settings, outside the portable profile.

Open **Modpack connection** to rescan, **Relink** to select a new instance,
or **Unlink** to remove the association. Moving to another computer requires
linking again. Linking alone does not change any Minecraft files.

## Installing Connect

Close Minecraft, select the linked profile and click **Install** below
**Modpack connection**. Check the destination and confirm.
Craft one MCCalc Remote by placing an iron ingot directly above a piece of paper in your inventory crafting grid.

Unsupported instances show **Unsupported** instead of installer buttons.
Hover over the banner for details.
The desktop app verifies the bundled V0.9.0 JAR and copies it into the
instance's mods folder. Launch Minecraft to load it. This release supports
Minecraft 1.20.1 with Forge 47.4.29 or newer in the 47 series only.
Install is disabled for unavailable or incompatible links. Connect is checked
before confirmation and again before copying. Existing installations are not
replaced. Unlinking does not uninstall Connect.

**Update** replaces a recognised older Connect release with the bundled
version. It does not download releases or replace the desktop application.
**Uninstall** removes Connect from the active mods folder but retains the
profile link. Both require confirmation and keep the previous JAR in a
separate `MCCalc-backup-*` folder in the instance root. Unknown builds and
duplicate installations must be resolved manually.

## Standalone mode

Unlinked profiles work offline by default. For a linked profile, open
**Modpack connection**, tick **Standalone mode** and save. This closes the
desktop listener and hides Connect controls without removing the link,
installed mod or imported recipes. Untick and save to reconnect.

## AE Bridge

Craft one Bridge in a 3x3 grid with a 1k ME Storage Component at the top
centre, an MCCalc Remote in the centre and Fluix ME Glass Cable in all
seven remaining slots. The Remote is consumed. The display faces you on
placement. Its light is green when the ME network is online and red otherwise.

With AE2 installed (target: Forge 15.4.12), place an MCCalc AE Bridge
against an ME cable on any face. It draws 1 AE/t and requires no channel.
Right-click to inspect power and desktop connectivity. The linked desktop
shows the last inspected Bridge's state until it unloads or is removed.
Re-place Bridges from older releases if they have no block entity.

In a local single-player world, keep the game running unpaused. Open
**ME Inventory** to request a searchable snapshot of stored items and fluids.
Refresh to read again. The 2B+ display cap applies to counts above two billion
items or mB; calculations use the full reported count.

Enable **Use ME inventory** to request fresh stock on each calculation.
**Target stock** counts finished products already stored. **Additional production**
ignores finished stock. Both use intermediate and raw stock once across the plan.
Recipes match by display name (case insensitive) and material type. Tagged
entries and ambiguous names are listed but excluded from allocation.
Inventory is never written to profiles or the calculation cache. If the request
fails, check the Bridge and retry. Snapshots are limited to 100,000 entries
and 16 MiB. No items are reserved or extracted and no crafts are issued.

## Live planning

Select **Use ME inventory**, **Target stock** and **Live planning**, then
press **Calculate**. Choose a 5, 15 (default), 30 or 60 second interval.
The monitor skips busy intervals. Removing finished products increases
the shortfall again, even after reaching 100%. This measures stored stock,
not cumulative production. Stock progress shows demand before rounding,
after crediting stored products higher up the chain. Fluids use mB.

From-scratch and remaining times are model estimates, not measured rates.
Live planning reuses the cached production blueprint for your target, building
one if needed. Stock changes update quantities and timing without searching
for other routes. Press **Reoptimise** to compare routes using current stock.
The chosen routes persist across restarts until you clear the cache or change
a relevant recipe. Unrelated recipe edits leave monitoring running.
If the Bridge disconnects, the last plan stays visible as outdated until a
fresh snapshot arrives. Reopen the Bridge if it unloaded. Changing the target
or profile stops monitoring. No live stock is saved to disk.

## ME Patterns

Right-click an online Bridge in an unpaused single-player world, then open
**ME Patterns**. Refresh reads the network's advertised patterns on demand
(up to 20,000 patterns and 16 MiB). Search by name or registry ID.
Statuses compare against current profile recipes using the displayed machine.
Select rows and choose a machine override for bulk approval. Processing
patterns require an explicit machine. Exact duplicates are skipped.

Use **Review in editor** to create an unsaved draft. Choose substitutions
before opening the editor. Tagged items, returned containers, custom types
and multiple outputs require individual review. Each output becomes a
separate option with the full inputs, without credit for byproducts.
Registry IDs and tags are for review only. Unsupported entries are counted
as skipped. Approved recipes remain in the profile after disconnection.

## Live Recipe Transfer

Run the desktop app and Minecraft under the same local user account.
Select the profile linked to the running instance. The desktop shows
**Connect: live** after the client checks in. The Remote shows the active
profile. Discovery uses a temporary session record under `~/.mccalculator/`
and a loopback-only socket. Only use trusted local applications and mods.

With JEI installed, open the MCCalc Remote and use JEI's transfer (+) button
on a recipe. Scroll the output and input grids independently. Select a slot
to edit its quantity and output chance or reusable flag. Use the arrows
beside the ingredient name to switch alternatives. Enter the machine manually
or cycle JEI suggestions. Chances default to 100% and must be set manually.
**Approve & Save** sends a single recipe, including Desired route and Base
material, to the active linked profile. For multiple outputs, select one
output and use **Save selected**. Each save includes the full inputs; this
does not model shared byproducts. Items are matched by display name and unit,
not registry ID or NBT. Check for variants with identical names.

The desktop rejects duplicates and protects unsaved drafts. Close any open
desktop dialog and save or clear edits before trying again. Offline saves
are disabled. No queue or automatic retries: if a reply is lost, check the
profile before approving again. Clear only clears the Remote draft.

Build from the companion directory with Java 17 and PowerShell:
`./build.ps1 -Libraries <launcher-libraries-folder> -Jei <JEI-jar-path> -Ae2 <AE2-jar-path>`.
The target is Forge 47.4.29 and JEI 15.75.0.244 for Minecraft 1.20.1.

Build a portable release from the repository root on 64-bit Windows with
the dependencies above and PyInstaller 6 installed. Run `./package.ps1`
in PowerShell. Upload the ZIP from `dist/` as a GitHub release asset.

## Calculation Cache

The app stores recent calculations in `calculation-cache/` beside the profile
folder. You can leave this folder behind when moving computers. Each profile
has its own cache. Choose **Clear cache** to remove its saved calculations
without changing recipes, machines or preferences.

Repeat requests can reuse the whole plan, even after a restart or an unrelated
recipe edit. Changes to reachable recipes (including alternatives), routes,
base materials or machine settings trigger a fresh optimisation. Matching
material calculations and machine schedules can still be reused. A new app
version starts with fresh results.

## Profile Recovery

Each save verifies a new copy before replacing the active folder. The previous
version goes into `profile-backups/save-<UTC timestamp>-<profile name>/`.
These local backups are ignored by Git and kept until you remove them.
Keep a separate copy on another drive and periodically clear older versions.

To restore, close the app, move the current profile folder somewhere safe,
then copy the chosen backup folder into `profile/` under its original profile
name. Reopen the app and check the recipes. Leave `pending/` alone: the app
uses it to recover interrupted saves on startup.

Use one running copy of the app at a time. If files change externally,
restart before saving. If a profile opens read-only, check the reported
files and recipe count against a backup before editing anything.

## Core Workflow

1. Create or select a profile for your modpack.
2. Add recipes in **Add or edit recipe**.
3. Set the output item, output amount, machine/process, and inputs.
4. Save the recipe.
5. Choose a desired item and amount in **Calculate production**.
6. Press **Calculate**.

The result shows:

- raw/base requirements
- crafting workload
- time estimate
- route choices and supply-chain summary

## Finding Recipes

Start typing an ingredient, output, desired item or machine to see matches
from the active profile. Choose with the mouse or arrow keys and Enter.
Escape dismisses suggestions. New names are always allowed. Selecting a
material sets its unit when only one unit is known.

Use **Search recipes** to filter by output, input or machine. Checked fields
are combined: a match in any one is enough. Select **Inputs** to find recipes
that use a particular material. The dropdown also filters for multiple
routes, preferred routes, base materials or missing recipes.

**Missing recipes** lists referenced materials without a recipe or base
designation. Search this list by material name. Double-click a row or press
Enter to start a fresh recipe with its name and unit filled in. Saving the
new recipe removes it from the missing list.

Before replacing an edited recipe, switching profiles or closing the app,
choose **Save** to write the recipe to its original profile, **Discard** to
continue without saving, or **Cancel** to keep editing. If validation or
saving fails, the editor stays open. This is a prompt, not autosave.

## Right-click Menus

Right-click a recipe to edit it, calculate its output, change route or base
settings, or find recipes that use it. For multiple routes, expand the group
and right-click the individual route. Opening a menu does not change the
production target.

Right-click a missing material to create its recipe or mark it as a base
material without a placeholder recipe. To undo this, choose **Base materials**
in the browser and untick **Base material** from the material's menu.

Ingredient menus let you insert, reorder and remove rows or mark an input as
reusable. Results menus offer recipe lookup and copying. **Copy entire table**
uses tab-separated columns and unabridged quantities. Fluid requirements are
copied in mB. Supply-chain text can also be selected and copied as displayed.

## Output Chance

Choose **Guaranteed** (the default) or **Chance** and enter a percentage
above 0 and up to 100. Enter the full amount received on a successful drop.
For example, requesting 4 items from a 25% chance of 3 requires 2 successful
drops. The calculator estimates 8 attempts and 2 leftover items.

The planner rounds the average attempt count up to whole crafts and uses
it for materials, route comparisons and timing. This assumes independent
attempts at a fixed rate. Actual results may vary; this is not a guarantee.

## Recipes

Saving checks the active profile for a matching output, batch size, machine,
chance and ingredient totals. Ingredient order, repeated rows, capitalisation
and equivalent fluid units do not create new routes. Guaranteed output matches
100% chance. Consumed and reusable amounts are counted separately.
Choose **View existing** to inspect a match without losing your draft.
Existing duplicates are not removed automatically.

Each recipe has:

- output item
- output amount
- output unit
- machine/process
- input items
- input amounts
- input units

Supported units:

- `item`
- `B`
- `mB`

Fluid conversion:

```text
1B = 1000mB
```

## Shared Production And Surplus

Each calculation starts from zero. The planner combines demand from all
branches for each material before rounding up to whole batches. If two
processes need 5 and 3 plates, a press making 4 per batch runs twice.
The process needing three plates can use the first batch immediately. Fluids use
the same rule after converting buckets to mB.

**Surplus materials** lists leftover output, including any extra final
items. Nothing carries over to the next calculation. Each material uses
one route for its combined demand, chosen across the entire factory.

## Reusable Inputs

Some recipes use an item without consuming it, such as molds, casts, tools, or crafting catalysts.

Use the **Doesn't use** checkbox on an input row for these items. The calculator will treat that input as required, but not consumed per craft.

## Alternate Routes

You can add multiple recipes with the same output item.

The calculator searches combinations of routes across the whole supply chain.
It honours preferred routes and base materials, rejects circular dependencies,
and ranks plans in this order, breaking ties at each step:

1. Fewest distinct missing materials. Fully defined plans win whenever possible.
2. Least total raw quantity, including missing inputs (items and mB added directly).
3. Least leftover production, including the final output.
4. Fewest crafts.
5. Shortest parallel completion time. If timings are missing among tied plans,
   known times are preferred and the time comparison is marked incomplete.

Missing inputs remain in requirements and appear in red under **No recipe**.
If all routes loop, select a different preferred route or mark a supply as a base material.

The exact search runs in the background and skips branches that cannot win.
Complex searches can still take a long time. **Cancel** returns the best plan
evaluated so far, if any, without claiming it is optimal.

For routes you know should always be used, tick:

```text
Desired route for this output
```

Desired routes override automatic route choice for that output.

## Base Materials

Sometimes you want the calculator to stop expanding an item, even if a recipe exists for it. For example, passive farm outputs, buffered materials, or anything you simply want counted as a requirement.

Tick:

```text
Treat output as base material
```

That item will then appear as a raw/base requirement instead of being recursively crafted.

## Machine Settings And Time

Machine/process settings are stored per profile from the **Machines** button.

Select a row, change its name and click **Save machine** to rename it across
the active profile. Use **New** to start a separate entry. **Delete machine**
removes the machine and clears its assignments without deleting recipes.
**Clear settings** removes the saved timing and capacity, so the name still
appears if a recipe uses it.

Each machine/process can have:

- `Ticks per craft`
- `Simultaneous crafts`

Minecraft runs at:

```text
20 ticks = 1 second
```

Each material has a dedicated process, even when two recipes share the same
machine settings. Outputs enter a shared buffer on completion, with zero
transfer delay. A process can start on that same tick if a slot is free and
all ingredients are available. Base and missing inputs are available at tick
zero. Reusable inputs are reserved once per process.

The scheduler works backwards from the final output to find the latest
feasible starts for each supplier. It reserves enough whole batches for every
downstream deadline, then shifts the schedule to start at tick zero. This
minimises total completion time under these assumptions. The Finish columns
show when each process finishes in that schedule, not its running time.
Actual network delays, shared machine capacity and delivery limits are excluded.

If a machine/process does not have ticks per craft set, the time estimate will show that timing is unknown for that process.

## CPU Usage

Workers controls parallel scheduling for large production plans. Auto uses
half the logical processors reported to Python, rounded down, with a minimum
of one and a maximum of four. Choose 1 for single-process scheduling, or a
lower limit if Minecraft needs more headroom. This limits worker processes,
not CPU utilisation. The main process still manages routes and the cache.

Small plans and full cache hits skip multiprocessing. Independent machines
can run in separate workers; shared suppliers wait for all consumer deadlines.
Changing the worker limit does not invalidate cached plans.

## Current Limitations

- Recipes are entered manually.
- Automatic route choice is based on expanded raw/base quantity, not custom material value.
- The optimiser does not mix recipes for a single material or model item rarity, EMC or energy.
- Each recipe models a single output, not multiple simultaneous drops.
- Time estimates are a planning aid and may not match every mod's internal automation behavior.
