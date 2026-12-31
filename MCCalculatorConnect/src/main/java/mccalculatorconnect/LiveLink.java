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
        JsonObject msg = new JsonObject();
        msg.addProperty("protocol", 1);
        msg.addProperty("token", session.token());
        msg.addProperty("action", recipe == null ? "ping" : "save");
        if (recipe != null) msg.add("recipe", recipe);
        try (Socket socket = new Socket(Proxy.NO_PROXY)) {
            socket.connect(new InetSocketAddress("127.0.0.1", session.port()), 750);
            socket.setSoTimeout(recipe == null ? 1500 : 10000);
            socket.getOutputStream().write((msg + "\n").getBytes(StandardCharsets.UTF_8));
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
