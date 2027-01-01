package mccalculatorconnect;

import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.world.item.context.BlockPlaceContext;
import net.minecraft.world.level.block.HorizontalDirectionalBlock;
import net.minecraft.world.level.block.state.StateDefinition;
import net.minecraft.world.level.block.state.properties.BooleanProperty;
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
import net.minecraft.world.level.block.EntityBlock;
import net.minecraft.world.level.block.entity.*;
import net.minecraftforge.fml.ModList;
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
        BridgeBlock::new);
    private static final DeferredRegister<BlockEntityType<?>> ENTITIES =
        DeferredRegister.create(ForgeRegistries.BLOCK_ENTITY_TYPES, ID);
    static final RegistryObject<BlockEntityType<BridgeEntity>> TYPE = ENTITIES.register("mccalc_ae_bridge",
        () -> BlockEntityType.Builder.<BridgeEntity>m_155273_(Connect::makeBridge, BRIDGE.get()).m_58966_(null));

    private static BridgeEntity makeBridge(BlockPos pos, BlockState state) {
        return ModList.get().isLoaded("ae2") ? new AeBridge(pos, state) : new BridgeEntity(pos, state);
    }

    static final BooleanProperty ONLINE = BooleanProperty.m_61465_("online");

    private static final class BridgeBlock extends HorizontalDirectionalBlock implements EntityBlock {
            BridgeBlock() {
                super(BlockBehaviour.Properties.m_284310_().m_60913_(2f, 6f));
                m_49959_(m_49966_().m_61124_(f_54117_, Direction.NORTH).m_61124_(ONLINE, false));
            }
            @Override protected void m_7926_(StateDefinition.Builder<Block, BlockState> builder) {
                builder.m_61104_(f_54117_, ONLINE);
            }
            @Override public BlockState m_5573_(BlockPlaceContext context) {
                return m_49966_().m_61124_(f_54117_, context.m_8125_().m_122424_());
            }
            @Override public BlockEntity m_142194_(BlockPos pos, BlockState state) {
                return makeBridge(pos, state);
            }
            @Override public <T extends BlockEntity> BlockEntityTicker<T> m_142354_(
                    Level level, BlockState state, BlockEntityType<T> type) {
                if (level.m_5776_() || type != TYPE.get()) return null;
                return (world, pos, block, entity) -> {
                    BridgeEntity bridge = (BridgeEntity)entity;
                    bridge.tick(world);
                    boolean online = "Online".equals(bridge.status);
                    if (block.m_61143_(ONLINE) != online)
                        world.m_7731_(pos, block.m_61124_(ONLINE, online), 2);
                };
            }
            @Override
            public InteractionResult m_6227_(BlockState state, Level level, BlockPos pos,
                    Player player, InteractionHand hand, BlockHitResult hit) {
                boolean client = level.m_5776_();
                if (client) DeviceScreen.open(level, pos);
                return InteractionResult.m_19078_(client);
            }
    }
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
        ENTITIES.register(bus);
        bus.addListener(Connect::creativeTabs);
    }

    private static void creativeTabs(BuildCreativeModeTabContentsEvent event) {
        switch (event.getTabKey().m_135782_().toString()) {
            case "minecraft:tools_and_utilities" -> event.accept(REMOTE);
            case "minecraft:redstone_blocks" -> event.accept(BRIDGE_ITEM);
        }
    }
}
