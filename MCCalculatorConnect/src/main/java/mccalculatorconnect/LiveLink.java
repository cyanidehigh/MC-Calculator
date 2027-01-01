package mccalculatorconnect;

import com.google.gson.*;
import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.security.MessageDigest;
import java.util.*;
import java.util.concurrent.*;

final class LiveLink {
    record Session(int port, String token, String profile) {}
    private static volatile Session current;
    static volatile String bridge;
    record Source(String id, java.util.function.Function<Boolean, CompletableFuture<JsonArray>> read) {}
    static volatile Source source;
    private static volatile long lastPing;
    private static boolean started;

    static Session live() {
        return System.nanoTime() - lastPing < 5_000_000_000L ? current : null;
    }

    static synchronized void start(Path folder) {
        if (started) return;
        started = true;
        var timer = Executors.newSingleThreadScheduledExecutor(r -> {
            var thread = new Thread(r, "MCCalc heartbeat");
            thread.setDaemon(true);
            return thread;
        });
        timer.scheduleWithFixedDelay(() -> {
            try {
                Path file = endpoint(folder);
                if (!Files.isRegularFile(file) || Files.size(file) > 1024) {
                    current = null;
                    return;
                }
                JsonObject data = JsonParser.parseString(Files.readString(file)).getAsJsonObject();
                Session session = new Session(data.get("port").getAsInt(), data.get("token").getAsString(), "");
                JsonObject reply = request(session, null);
                if (!"live".equals(reply.get("result").getAsString())) throw new IOException();
                current = new Session(session.port(), session.token(), reply.get("profile").getAsString());
                lastPing = System.nanoTime();
                Source active = source;
                String kind = reply.has("patterns") ? "patterns" : "inventory";
                if (active != null && reply.has(kind) && active.id().equals(reply.get("source").getAsString())) {
                    JsonObject snapshot = new JsonObject();
                    snapshot.add(kind, reply.get(kind));
                    try {
                        JsonArray rows = active.read().apply(kind.equals("patterns")).get(3, TimeUnit.SECONDS);
                        if (source == active) snapshot.add("rows", rows);
                    } catch (Exception unavailable) {
                        // No rows signals failure, distinct from an empty network.
                    }
                    if (source == active) exchange(session, null, snapshot);
                }
            } catch (Exception unavailable) {
                current = null;
            }
        }, 0, 1500, TimeUnit.MILLISECONDS);
    }

    static Path endpoint(Path folder) throws Exception {
        String path = folder.toRealPath().toString();
        if (File.separatorChar == '\\') path = path.toLowerCase(Locale.ROOT);
        byte[] key = MessageDigest.getInstance("SHA-256").digest(path.getBytes(StandardCharsets.UTF_8));
        return Path.of(System.getProperty("user.home"), ".mccalculator", HexFormat.of().formatHex(key) + ".json");
    }

    static JsonObject request(Session session, JsonObject recipe) throws IOException {
        return exchange(session, recipe, null);
    }

    private static JsonObject exchange(Session session, JsonObject recipe, JsonObject snapshot) throws IOException {
        JsonObject msg = new JsonObject();
        msg.addProperty("protocol", 1);
        msg.addProperty("token", session.token());
        msg.addProperty("action", recipe == null ? "ping" : "save");
        String status = bridge;
        Source active = source;
        if (active != null) msg.addProperty("source", active.id());
        if (snapshot != null) {
            msg.addProperty("action", snapshot.has("patterns") ? "patterns" : "inventory");
            msg.add("snapshot", snapshot);
        }
        if (recipe == null && status != null) msg.addProperty("bridge", status);
        if (recipe != null) msg.add("recipe", recipe);
        try (Socket socket = new Socket(Proxy.NO_PROXY)) {
            socket.connect(new InetSocketAddress("127.0.0.1", session.port()), 750);
            socket.setSoTimeout(recipe == null ? 1500 : 10000);
            byte[] payload = (msg + "\n").getBytes(StandardCharsets.UTF_8);
            if (payload.length > 16 * 1024 * 1024) {
                // Report a failed refresh without dropping the live session or
                // ever representing a truncated inventory as an empty network.
                if (snapshot == null) throw new IOException("Payload too large");
                snapshot.remove("rows");
                payload = (msg + "\n").getBytes(StandardCharsets.UTF_8);
            }
            socket.getOutputStream().write(payload);
            byte[] bytes = socket.getInputStream().readNBytes(4096);
            return JsonParser.parseString(new String(bytes, StandardCharsets.UTF_8)).getAsJsonObject();
        }
    }

    static CompletableFuture<String> save(Session session, JsonObject recipe) {
        // One attempt on the session visible at approval. Never replay on reconnect.
        var result = new CompletableFuture<String>();
        Thread transfer = new Thread(() -> {
            try {
                if (!session.equals(live())) result.complete("Offline. Approve again");
                else result.complete(request(session, recipe).get("result").getAsString());
            } catch (Exception lost) {
                result.complete("No reply. Check desktop");
            }
        }, "MCCalc save");
        transfer.setDaemon(true);
        transfer.start();
        return result;
    }
}
