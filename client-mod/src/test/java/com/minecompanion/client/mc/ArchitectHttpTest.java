package com.minecompanion.client.mc;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotEquals;

import com.google.gson.JsonParser;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.time.Duration;
import java.util.Map;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.atomic.AtomicInteger;
import org.junit.jupiter.api.Test;

class ArchitectHttpTest {
    private static final String DATA = "{\"world\":\"test\"}";

    @Test
    void loopbackAuthenticationAndStrictDecodingPrecedeDispatch() throws Exception {
        var calls = new AtomicInteger();
        try (var listener = new ArchitectHttp((path, data) -> {
                 calls.incrementAndGet();
                 if (path.equals("/apply")) {
                     return CompletableFuture.failedFuture(
                             new ArchitectService.ErrorResponse(403, "approval_required"));
                 }
                 return CompletableFuture.completedFuture(Map.of("result", "ok"));
             });
             var client = HttpClient.newBuilder().version(HttpClient.Version.HTTP_1_1).build()) {
            var file = JsonParser.parseString(listener.credential(1, "test", "save")).getAsJsonObject();
            String token = file.get("token").getAsString();
            var url = URI.create("http://127.0.0.1:" + file.get("port").getAsInt());
            var query = HttpRequest.newBuilder(url.resolve("/info"))
                    .timeout(Duration.ofSeconds(5))
                    .header("Content-Type", "application/json")
                    .POST(HttpRequest.BodyPublishers.ofString(DATA));
            var body = HttpResponse.BodyHandlers.ofString();
            assertEquals(401, client.send(query.build(), body).statusCode());
            query.header("Authorization", "Bearer " + token);
            var origin = query.copy().header("Origin", "null");
            assertEquals(403, client.send(origin.build(), body).statusCode());
            assertEquals(404, client.send(query.copy().uri(url.resolve("/info?x=1")).build(), body)
                    .statusCode());
            for (String invalid : new String[]{
                    "{\"world\":\"x\",\"world\":\"y\"}", "{\"x\":1.1}", "{\"x\":1e2}",
                    "{\"x\":[[[1]]]}", "{\"x\":true}", "{\"x\":{}}", "null", DATA + DATA
            }) {
                var bad = query.copy().POST(HttpRequest.BodyPublishers.ofString(invalid));
                assertEquals(400, client.send(bad.build(), body).statusCode());
            }
            var large = query.copy().POST(HttpRequest.BodyPublishers.ofString("x".repeat(65537)));
            assertEquals(413, client.send(large.build(), body).statusCode());
            assertEquals(0, calls.get());
            var result = client.send(query.build(), body);
            assertEquals(200, result.statusCode());
            assertFalse(result.body().contains(token));
            var denied = client.send(query.uri(url.resolve("/apply")).build(), body);
            assertEquals(403, denied.statusCode());
            assertEquals("{\"error\":\"approval_required\"}", denied.body());
            assertEquals(2, calls.get());
            try (var other = new ArchitectHttp((uri, req) -> CompletableFuture.completedFuture(Map.of()))) {
                assertNotEquals(token, JsonParser.parseString(other.credential(1, "other", "save"))
                        .getAsJsonObject().get("token").getAsString());
            }
        }
    }
}
