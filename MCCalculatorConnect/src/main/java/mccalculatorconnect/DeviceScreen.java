package mccalculatorconnect;

import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.GuiGraphics;
import net.minecraft.client.gui.components.Button;
import net.minecraft.client.gui.screens.Screen;
import net.minecraft.network.chat.Component;

final class DeviceScreen extends Screen {
    private static net.minecraft.core.BlockPos selected;
    private static java.lang.ref.WeakReference<net.minecraft.world.level.Level> world =
        new java.lang.ref.WeakReference<>(null);

    static void open(net.minecraft.world.level.Level level, net.minecraft.core.BlockPos pos) {
        LiveLink.source = null;
        selected = pos.m_7949_();
        world = new java.lang.ref.WeakReference<>(level);
        refresh();
        Minecraft.m_91087_().m_91152_(new DeviceScreen());
    }

    private DeviceScreen() {
        super(Component.m_237113_("MCCalc AE Bridge"));
    }

    static void refresh() {
        if (selected == null) return;
        var level = world.get();
        if (level == null || Minecraft.m_91087_().f_91073_ != level) {
            selected = null;
            LiveLink.bridge = null;
        } else if (level.m_7702_(selected) instanceof BridgeEntity bridge) {
            LiveLink.bridge = bridge.status;
            var server = Minecraft.m_91087_().m_91092_();
            if (!"Online".equals(bridge.status) || server == null) {
                LiveLink.source = null;
            } else if (LiveLink.source == null) {
                var dimension = level.m_46472_();
                var pos = selected;
                LiveLink.source = new LiveLink.Source(java.util.UUID.randomUUID().toString(),
                    patterns -> java.util.concurrent.CompletableFuture.supplyAsync(() -> {
                        var world = server.m_129880_(dimension);
                        if (world == null || !world.m_46805_(pos)
                                || !(world.m_7702_(pos) instanceof BridgeEntity entity))
                            throw new IllegalStateException("Bridge unloaded");
                        return patterns ? entity.patterns() : entity.inventory();
                    }, server));
            }
        } else {
            selected = null;
            LiveLink.bridge = null;
        }
        if (selected == null) LiveLink.source = null;
    }

    @Override
    protected void m_7856_() { // init
        m_142416_(Button.m_253074_(Component.m_237113_("Close"), button -> m_7861_())
            .m_252987_(f_96543_ / 2 - 45, f_96544_ / 2 + 23, 90, 20).m_253136_());
    }

    @Override
    public void m_88315_(GuiGraphics gui, int mouseX, int mouseY, float delta) {
        m_280273_(gui);
        int x = f_96543_ / 2, y = f_96544_ / 2;
        gui.m_280509_(x - 112, y - 54, x + 112, y + 54, 0xff8a7350);
        gui.m_280509_(x - 111, y - 53, x + 111, y + 53, 0xff17181b);
        gui.m_280653_(f_96547_, m_96636_(), x, y - 41, 0xffffbf47);
        String state = LiveLink.bridge;
        gui.m_280137_(f_96547_, "ME: " + (state == null ? "Unavailable" : state),
            x, y - 23, "Online".equals(state) ? 0xff81e8a0 : 0xffffbf47);
        gui.m_280137_(f_96547_, "Idle: 1 AE/t   Channels: 0", x, y - 9, 0xffb5bbc0);
        var session = LiveLink.live();
        String link = session == null ? "Desktop: Offline" : "Live: " + session.profile();
        gui.m_280137_(f_96547_, f_96547_.m_92834_(link, 204), x, y + 6,
            session == null ? 0xffb5bbc0 : 0xff81e8a0);
        super.m_88315_(gui, mouseX, mouseY, delta);
    }

    @Override
    public boolean m_7043_() { return false; } // Do not pause single-player worlds.
}
