package mccalculatorconnect;

import java.util.*;
import mezz.jei.api.IModPlugin;
import mezz.jei.api.JeiPlugin;
import mezz.jei.api.gui.ingredient.IRecipeSlotsView;
import mezz.jei.api.recipe.RecipeType;
import mezz.jei.api.recipe.RecipeIngredientRole;
import mezz.jei.api.recipe.transfer.*;
import mezz.jei.api.registration.IRecipeTransferRegistration;
import mezz.jei.api.runtime.IJeiRuntime;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.inventory.MenuType;
import net.minecraft.world.item.ItemStack;
import net.minecraftforge.fluids.FluidStack;
import mccalculatorconnect.RemoteMenu.*;

@JeiPlugin
public final class RemoteJei implements IModPlugin, IRecipeTransferHandler<RemoteMenu, Object> {
    private IJeiRuntime runtime;
    private IRecipeTransferHandlerHelper errors;

    @Override public ResourceLocation getPluginUid() { return new ResourceLocation(Connect.ID, "remote"); }
    @Override public Class<RemoteMenu> getContainerClass() { return RemoteMenu.class; }
    @Override public Optional<MenuType<RemoteMenu>> getMenuType() { return Optional.empty(); }
    @Override public RecipeType<Object> getRecipeType() {
        return RecipeType.create(Connect.ID, "capture", Object.class);
    }

    @Override public void registerRecipeTransferHandlers(IRecipeTransferRegistration registry) {
        errors = registry.getTransferHelper();
        registry.addUniversalRecipeTransferHandler(this);
    }

    @Override public void onRuntimeAvailable(IJeiRuntime jei) {
        runtime = jei;
        RemoteMenu.ready = true;
    }

    @Override public void onRuntimeUnavailable() {
        RemoteMenu.ready = false;
        runtime = null;
    }

    @Override public IRecipeTransferError transferRecipe(IRecipeTransferContext<Object, RemoteMenu> ctx,
                                                         boolean execute) {
        if (!execute) return null;
        List<String> stations = runtime.getRecipeManager().createRecipeCatalystLookup(ctx.getRecipeType())
            .getItemStack().map(s -> s.m_41786_().getString()).distinct().toList();
        var error = capture(ctx.getContainer(), ctx.getRecipeSlots(), stations);
        if (error == null) ctx.completeRecipeTransfer(RecipeTransferResult.SUCCESS);
        return error;
    }

    @Override public IRecipeTransferError transferRecipe(RemoteMenu menu, Object recipe,
            IRecipeSlotsView slots, Player player, boolean max, boolean execute) {
        return execute ? capture(menu, slots, List.of()) : null;
    }

    private static Part part(Object value) {
        if (value instanceof ItemStack s && !s.m_41619_())
            return new Part(s.m_41720_(), s.m_41783_(), s.m_41786_().getString(),
                            s.m_41777_(), s.m_41613_(), "");
        if (value instanceof FluidStack f && !f.isEmpty())
            return new Part(f.getFluid(), f.getTag(), f.getDisplayName().getString(),
                            ItemStack.f_41583_, f.getAmount(), " mB");
        return null;
    }

    private static boolean same(Part a, Part b) {
        return a.identity() == b.identity() && Objects.equals(a.tag(), b.tag()) && a.count() == b.count();
    }

    private IRecipeTransferError error(String message) {
        return errors.createUserErrorWithTooltip(Component.m_237113_(message));
    }

    private IRecipeTransferError capture(RemoteMenu menu, IRecipeSlotsView slots, List<String> stations) {
        List<Group> groups = new ArrayList<>();
        for (var slot : slots.getSlotViews()) {
            var role = slot.getRole();
            if (role == RecipeIngredientRole.RENDER_ONLY || slot.isEmpty()) continue;
            List<Part> options = new ArrayList<>();
            for (var typed : slot.getAllIngredientsList()) {
                Part p = part(typed.getIngredient());
                if (p == null) return error("Unsupported JEI ingredient. No recipe captured.");
                options.add(p);
            }
            if (options.isEmpty()) continue;
            Part shown = slot.getDisplayedIngredient().map(i -> part(i.getIngredient())).orElse(null);
            int selected = 0;
            for (int i = 0; shown != null && i < options.size(); i++)
                if (same(options.get(i), shown)) { selected = i; break; }
            merge(groups, new Group(role.name(), options, selected, 1));
        }
        if (groups.stream().noneMatch(g -> g.role().equals("OUTPUT")))
            return error("JEI did not expose a recipe output.");
        groups.sort(Comparator.comparingInt(g -> g.role().equals("OUTPUT") ? 0 : 1));
        menu.capture(groups, stations);
        return null;
    }

    // Never collapse distinct substitution sets, NBT variants or catalysts.
    static void merge(List<Group> groups, Group next) {
        outer: for (int i = 0; i < groups.size(); i++) {
            Group g = groups.get(i);
            if (!g.role().equals(next.role()) || g.choices().size() != next.choices().size()
                    || g.selected() != next.selected()) continue;
            for (int j = 0; j < g.choices().size(); j++)
                if (!same(g.choices().get(j), next.choices().get(j))) continue outer;
            groups.set(i, new Group(g.role(), g.choices(), g.selected(), g.slots() + 1));
            return;
        }
        groups.add(next);
    }
}
