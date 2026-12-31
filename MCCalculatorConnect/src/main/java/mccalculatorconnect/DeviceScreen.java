package mccalculatorconnect;

import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.GuiGraphics;
import net.minecraft.client.gui.components.Button;
import net.minecraft.client.gui.screens.Screen;
import net.minecraft.network.chat.Component;

final class DeviceScreen extends Screen {
    private final boolean bridge;

    static void open(boolean bridge) {
        Minecraft.m_91087_().m_91152_(new DeviceScreen(bridge));
    }

    private DeviceScreen(boolean bridge) {
        super(Component.m_237113_(bridge ? "MCCalc AE Bridge" : "MCCalc Remote"));
        this.bridge = bridge;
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
        gui.m_280137_(f_96547_, bridge ? "ME network: Not connected" : "Recipe capture: Offline",
            x, y - 12, 0xffffffff);
        gui.m_280137_(f_96547_, bridge ? "AE2 integration pending" : "JEI integration pending",
            x, y + 3, 0xffb5bbc0);
        super.m_88315_(gui, mouseX, mouseY, delta);
    }

    @Override
    public boolean m_7043_() { return false; } // Do not pause single-player worlds.
}
