package mccalculatorconnect;

import net.minecraft.core.BlockPos;
import net.minecraft.nbt.CompoundTag;
import net.minecraft.network.protocol.game.ClientboundBlockEntityDataPacket;
import net.minecraft.world.level.Level;
import net.minecraft.world.level.block.entity.BlockEntity;
import net.minecraft.world.level.block.state.BlockState;

class BridgeEntity extends BlockEntity {
    String status = "AE2 unavailable";

    BridgeEntity(BlockPos pos, BlockState state) {
        super(Connect.TYPE.get(), pos, state);
    }

    void tick(Level level) {}

    com.google.gson.JsonArray inventory() { throw new IllegalStateException("AE2 unavailable"); }
    com.google.gson.JsonArray patterns() { throw new IllegalStateException("AE2 unavailable"); }

    // Sync only public state, never the grid's persistent data.
    @Override public CompoundTag m_5995_() {
        var tag = new CompoundTag();
        tag.m_128359_("BridgeStatus", status);
        return tag;
    }

    @Override public ClientboundBlockEntityDataPacket m_58483_() {
        return ClientboundBlockEntityDataPacket.m_195640_(this);
    }

    @Override public void m_142466_(CompoundTag tag) {
        if (tag.m_128441_("BridgeStatus")) status = tag.m_128461_("BridgeStatus");
        else super.m_142466_(tag);
    }
}
