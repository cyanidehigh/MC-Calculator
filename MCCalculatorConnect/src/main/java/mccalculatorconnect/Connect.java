package mccalculatorconnect;

import net.minecraft.core.BlockPos;
import net.minecraft.world.InteractionHand;
import net.minecraft.world.InteractionResult;
import net.minecraft.world.InteractionResultHolder;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.level.Level;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.phys.BlockHitResult;
import net.minecraft.world.item.BlockItem;
import net.minecraft.world.item.Item;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.state.BlockBehaviour;
import net.minecraftforge.event.BuildCreativeModeTabContentsEvent;
import net.minecraftforge.fml.common.Mod;
import net.minecraftforge.fml.javafmlmod.FMLJavaModLoadingContext;
import net.minecraftforge.registries.DeferredRegister;
import net.minecraftforge.registries.ForgeRegistries;
import net.minecraftforge.registries.RegistryObject;

@Mod(Connect.ID)
public final class Connect {
    public static final String ID = "mccalculatorconnect";
    private static final DeferredRegister<Block> BLOCKS = DeferredRegister.create(ForgeRegistries.BLOCKS, ID);
    private static final DeferredRegister<Item> ITEMS = DeferredRegister.create(ForgeRegistries.ITEMS, ID);

    // Runtime SRG names: Properties.of().strength(2, 6) and stacksTo(1).
    private static final RegistryObject<Block> BRIDGE = BLOCKS.register("mccalc_ae_bridge",
        () -> new Block(BlockBehaviour.Properties.m_284310_().m_60913_(2f, 6f)) {
            @Override
            public InteractionResult m_6227_(BlockState state, Level level, BlockPos pos,
                    Player player, InteractionHand hand, BlockHitResult hit) {
                boolean client = level.m_5776_();
                if (client) DeviceScreen.open(true);
                return InteractionResult.m_19078_(client);
            }
        });
    private static final RegistryObject<Item> BRIDGE_ITEM = ITEMS.register("mccalc_ae_bridge",
        () -> new BlockItem(BRIDGE.get(), new Item.Properties()));
    private static final RegistryObject<Item> REMOTE = ITEMS.register("mccalc_remote",
        () -> new Item(new Item.Properties().m_41487_(1)) {
            @Override
            public InteractionResultHolder<ItemStack> m_7203_(Level level, Player player, InteractionHand hand) {
                boolean client = level.m_5776_();
                if (client) RemoteScreen.open(player);
                return InteractionResultHolder.m_19092_(player.m_21120_(hand), client);
            }
        });

    public Connect(FMLJavaModLoadingContext context) {
        var bus = context.getModEventBus();
        BLOCKS.register(bus);
        ITEMS.register(bus);
        bus.addListener(Connect::creativeTabs);
    }

    private static void creativeTabs(BuildCreativeModeTabContentsEvent event) {
        switch (event.getTabKey().m_135782_().toString()) {
            case "minecraft:tools_and_utilities" -> event.accept(REMOTE);
            case "minecraft:redstone_blocks" -> event.accept(BRIDGE_ITEM);
        }
    }
}
