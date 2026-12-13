package com.minecompanion.client.mc;

import com.google.gson.Gson;
import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonPrimitive;
import com.google.gson.Strictness;
import com.google.gson.stream.JsonReader;
import com.google.gson.stream.JsonToken;
import com.minecompanion.client.mc.ArchitectService.ErrorResponse;
import com.sun.net.httpserver.Headers;
import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpServer;
import java.io.IOException;
import java.io.StringReader;
import java.net.InetSocketAddress;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.SecureRandom;
import java.util.HexFormat;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.ArrayBlockingQueue;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.ThreadPoolExecutor;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.TimeoutException;
import java.util.function.BiFunction;

/** Ephemeral per-world loopback transport, separate from the public world beacon. */
final class ArchitectHttp implements AutoCloseable {
    private static final Gson JSON = new Gson();
    private static final Set<String> ROUTES = Set.of(
            "/info", "/read", "/survey", "/authorize", "/apply");
    private final HttpServer listener;
    private final ThreadPoolExecutor executor = new ThreadPoolExecutor(
            2, 2, 0L, TimeUnit.SECONDS, new ArrayBlockingQueue<>(8),
            Thread.ofPlatform().daemon().name("Architect local HTTP-", 0).factory());
    private final String token;
    private final BiFunction<String, JsonObject, CompletableFuture<Map<String, ?>>> dispatch;

    ArchitectHttp(BiFunction<String, JsonObject, CompletableFuture<Map<String, ?>>> dispatch)
            throws IOException {
        this.dispatch = dispatch;
        byte[] bytes = new byte[32];
        new SecureRandom().nextBytes(bytes);
        token = HexFormat.of().formatHex(bytes);
        listener = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 8);
        listener.createContext("/", this::serve);
        listener.setExecutor(executor);
        listener.start();
    }

    String credential(long pid, String world, String saveKey) {
        return JSON.toJson(Map.of("pid", pid, "host", "127.0.0.1", "port", port(),
                "token", token, "minecraft", "26.1", "world", world, "saveKey", saveKey));
    }

    private int port() { return listener.getAddress().getPort(); }

    private void authenticate(HttpExchange exchange) {
        Headers headers = exchange.getRequestHeaders();
        if (!exchange.getRemoteAddress().getAddress().isLoopbackAddress()
                || headers.containsKey("Origin")
                || !List.of("127.0.0.1:" + port()).equals(headers.get("Host"))) {
            throw new ErrorResponse(403, "forbidden");
        }
        var auth = headers.get("Authorization");
        if (auth == null || auth.size() != 1 || !MessageDigest.isEqual(
                ("Bearer " + token).getBytes(StandardCharsets.US_ASCII),
                auth.getFirst().getBytes(StandardCharsets.US_ASCII))) {
            throw new ErrorResponse(401, "unauthorized");
        }
        if (!"POST".equals(exchange.getRequestMethod())
                || !ROUTES.contains(exchange.getRequestURI().toString())) {
            throw new ErrorResponse(404, "unknown_request");
        }
        if (!List.of("application/json").equals(headers.get("Content-Type"))
                || headers.containsKey("Content-Encoding") || headers.containsKey("Transfer-Encoding")) {
            throw new ErrorResponse(415, "expected_json");
        }
    }

    // Flat object of strings, integers, an optional resume flag and arrays at most two deep.
    private static JsonElement value(JsonReader reader, int depth) throws IOException {
        switch (reader.peek()) {
            case STRING:
                return new JsonPrimitive(reader.nextString());
            case NUMBER:
                String literal = reader.nextString();
                int number = Integer.parseInt(literal);
                if (!Integer.toString(number).equals(literal)) throw new IOException();
                return new JsonPrimitive(number);
            case BEGIN_ARRAY:
                if (depth >= 2) throw new IOException();
                JsonArray result = new JsonArray();
                reader.beginArray();
                while (reader.hasNext()) {
                    if (result.size() >= 1024) throw new IOException();
                    result.add(value(reader, depth + 1));
                }
                reader.endArray();
                return result;
            default:
                throw new IOException();
        }
    }

    private static JsonObject body(HttpExchange exchange) {
        try {
            var sizes = exchange.getRequestHeaders().get("Content-Length");
            if (sizes == null || sizes.size() != 1) throw new IOException();
            int size = Integer.parseInt(sizes.getFirst());
            if (size < 2 || size > 65536) throw new ErrorResponse(413, "invalid_size");
            byte[] bytes = exchange.getRequestBody().readNBytes(size);
            if (bytes.length != size) throw new IOException();
            var text = StandardCharsets.UTF_8.newDecoder().decode(ByteBuffer.wrap(bytes)).toString();
            var reader = new JsonReader(new StringReader(text));
            reader.setStrictness(Strictness.STRICT);
            var data = new JsonObject();
            reader.beginObject();
            while (reader.hasNext()) {
                var key = reader.nextName();
                if (data.has(key) || data.size() >= 8) throw new IOException();
                if (key.equals("resume") && reader.peek() == JsonToken.BOOLEAN) {
                    data.addProperty(key, reader.nextBoolean());
                } else {
                    data.add(key, value(reader, 0));
                }
            }
            reader.endObject();
            if (reader.peek() != JsonToken.END_DOCUMENT) throw new IOException();
            return data;
        } catch (IOException | IllegalStateException | NumberFormatException badRequest) {
            throw new ErrorResponse(400, "invalid_json");
        }
    }

    private Map<String, ?> invoke(HttpExchange exchange) {
        authenticate(exchange);
        var work = dispatch.apply(exchange.getRequestURI().getPath(), body(exchange));
        try {
            return work.get(5, TimeUnit.SECONDS);
        } catch (ExecutionException failure) {
            if (failure.getCause() instanceof ErrorResponse known) throw known;
            throw new ErrorResponse(503, "server_error");
        } catch (InterruptedException | TimeoutException failure) {
            work.cancel(false);
            if (failure instanceof InterruptedException) Thread.currentThread().interrupt();
            throw new ErrorResponse(503, "server_timeout");
        }
    }

    private void serve(HttpExchange exchange) throws IOException {
        try (exchange) {
            int status = 200;
            Map<String, ?> response;
            try {
                response = invoke(exchange);
            } catch (ErrorResponse failure) {
                status = failure.status;
                response = Map.of("error", failure.getMessage());
            } catch (RuntimeException unavailable) {
                status = 503;
                response = Map.of("error", "unavailable");
            }
            byte[] bytes = JSON.toJson(response).getBytes(StandardCharsets.UTF_8);
            exchange.getResponseHeaders().add("Content-Type", "application/json");
            exchange.getResponseHeaders().add("Cache-Control", "no-store");
            // Rejected bodies may still contain unread bytes. Do not reuse that connection.
            if (status != 200) exchange.getResponseHeaders().set("Connection", "close");
            exchange.sendResponseHeaders(status, bytes.length);
            exchange.getResponseBody().write(bytes);
        }
    }

    @Override
    public void close() {
        listener.stop(0);
        executor.shutdownNow();
    }
}
