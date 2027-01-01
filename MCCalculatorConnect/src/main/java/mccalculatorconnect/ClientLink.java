package mccalculatorconnect;

import net.minecraftforge.api.distmarker.Dist;
import net.minecraftforge.eventbus.api.SubscribeEvent;
import net.minecraftforge.fml.common.Mod;
import net.minecraftforge.fml.event.lifecycle.FMLClientSetupEvent;
import net.minecraftforge.fml.loading.FMLPaths;

@Mod.EventBusSubscriber(modid = Connect.ID, value = Dist.CLIENT, bus = Mod.EventBusSubscriber.Bus.MOD)
public final class ClientLink {
    @SubscribeEvent
    public static void setup(FMLClientSetupEvent event) {
        LiveLink.start(FMLPaths.GAMEDIR.get());
        net.minecraftforge.common.MinecraftForge.EVENT_BUS.addListener(ClientLink::tick);
    }

    private static void tick(net.minecraftforge.event.TickEvent.ClientTickEvent event) {
        if (event.phase == net.minecraftforge.event.TickEvent.Phase.END) DeviceScreen.refresh();
    }
}
