package com.minecompanion.client.core;

import static org.junit.jupiter.api.Assertions.*;
import static org.junit.jupiter.api.Assumptions.assumeTrue;

import com.minecompanion.client.core.ClientModels.CommandOutcome;
import com.minecompanion.client.core.ClientModels.MessageRole;
import com.minecompanion.client.core.ClientModels.MessageStatus;
import com.minecompanion.client.core.ClientModels.WsStatus;
import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.io.OutputStreamWriter;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Map;
import java.util.concurrent.TimeUnit;
import org.junit.jupiter.api.Test;

/**
 * End-to-end integration test connecting the Java {@link CompanionApiClient} and
 * {@link CompanionStore} to the real Python {@code companion.client_api.serve_client}
 * running {@link companion.controller.ApplicationController} in simulated mode.
 */
class RealPythonClientApiE2ETest {

    private static final String PYTHON_BIN =
            System.getenv().getOrDefault("MINECOMPANION_PYTHON", "python");

    @Test
    void connectsAndExecutesRealProtocolAgainstPythonClientApi() throws Exception {
        Path repoRoot = Path.of("..").toAbsolutePath().normalize();
        assumeTrue(Files.isRegularFile(repoRoot.resolve("companion/client_api.py")), "Missing companion/client_api.py");

        String pyScript = """
                import asyncio, json, os, secrets, sys
                from companion.agent import Agent
                from companion.client_api import serve_client
                from companion.controller import ApplicationController
                from companion.memory import Memory
                from companion.mock import MockBridge, MockModel
                from companion.scheduler import TaskScheduler
                from companion.schemas import Decision
                from main import client_credentials

                async def run_server():
                    game = MockBridge()
                    game.snapshot.players = ["Player"]
                    controller = ApplicationController(simulated=True)
                    model = MockModel([
                        Decision(reply="", tool="follow", arguments={"player": "Player"}),
                        Decision(reply="我在这里。", tool=None, arguments={}),
                    ])
                    scheduler = TaskScheduler(game)
                    controller.scheduler = scheduler
                    controller.agent = Agent(
                        game, model, controller.registry, scheduler, Memory(None),
                        "Player", events=controller.events, native_chat=False
                    )
                    controller.update(lifecycle="running", model="ready", auth="connected", game=await game.state())
                    worker = asyncio.create_task(controller.agent.run())
                    token = secrets.token_urlsafe(24)
                    async with serve_client(controller, token, 0) as port:
                        with client_credentials(port, token, controller.events.session) as cred_path:
                            print(str(cred_path), flush=True)
                            loop = asyncio.get_running_loop()
                            await loop.run_in_executor(None, sys.stdin.readline)
                    worker.cancel()
                    await asyncio.gather(worker, return_exceptions=True)
                    await scheduler.close()

                asyncio.run(run_server())
                """;

        ProcessBuilder pb = new ProcessBuilder(PYTHON_BIN, "-c", pyScript);
        pb.directory(repoRoot.toFile());
        pb.redirectError(ProcessBuilder.Redirect.INHERIT);
        Process proc = pb.start();
        try (var stdin = new OutputStreamWriter(proc.getOutputStream(), StandardCharsets.UTF_8);
             var stdout = new BufferedReader(new InputStreamReader(proc.getInputStream(), StandardCharsets.UTF_8))) {

            waitUntil(() -> {
                try {
                    return stdout.ready() || !proc.isAlive();
                } catch (java.io.IOException exc) {
                    throw new java.io.UncheckedIOException(exc);
                }
            }, 10000L);
            String credPathLine = stdout.readLine();
            assertNotNull(credPathLine, "Python ClientAPI failed to emit credential path");
            Path credPath = Path.of(credPathLine.trim());
            assertTrue(Files.isRegularFile(credPath), "Credential file missing: " + credPath);

            CredentialFile cred = CredentialFile.load(credPath);
            assertEquals("127.0.0.1", cred.host());

            CompanionStore store = new CompanionStore();
            try (CompanionApiClient client = new CompanionApiClient(store, Runnable::run, () -> cred)) {
                client.setAutoReconnect(false);
                client.connect(cred);

                waitUntil(() -> store.wsStatus() == WsStatus.CONNECTED && !store.session().isEmpty(), 5000L);
                assertEquals(cred.session(), store.session());
                assertTrue(store.snapshot().simulated());

                // 1. Send Chinese follow command
                CommandOutcome followOut = client.sendChat("跟着我。").get(5, TimeUnit.SECONDS);
                assertTrue(followOut.isOk());
                waitUntil(() -> store.messages().stream()
                        .anyMatch(m -> m.role() == MessageRole.COMPANION
                                && m.status() == MessageStatus.COMPLETED
                                && m.text().contains("跟随")), 5000L);
                assertNotNull(store.snapshot().task());
                assertEquals("follow", store.snapshot().task().skill());

                // 2. Stop active task
                CommandOutcome stopOut = client.stopTask().get(5, TimeUnit.SECONDS);
                assertTrue(stopOut.isOk());
                assertEquals(Boolean.TRUE, stopOut.confirmed());
                waitUntil(() -> store.snapshot().task() == null
                        || "paused".equals(store.snapshot().task().status()), 5000L);

                // 3. Update public config
                CommandOutcome cfgOut = client.updateConfig(Map.of(
                        "native_chat", true,
                        "max_steps", 18,
                        "eat_threshold", 15
                )).get(5, TimeUnit.SECONDS);
                assertTrue(cfgOut.isOk());
                assertTrue(cfgOut.config().nativeChat());
                assertEquals(18, cfgOut.config().maxSteps());
                assertEquals(15.0, cfgOut.config().eatThreshold());
                waitUntil(() -> store.config().maxSteps() == 18 && store.config().nativeChat(), 3000L);

                // 4. Reconnect with cursor and verify incremental replay continues cleanly
                long seqBefore = store.lastAppliedWsSeq();
                client.disconnect(true);
                assertFalse(client.canAutoDiscover());
                client.connect(cred);
                waitUntil(() -> store.wsStatus() == WsStatus.CONNECTED, 5000L);
                CommandOutcome chat2 = client.sendChat("今天适合盖房子吗？").get(5, TimeUnit.SECONDS);
                assertTrue(chat2.isOk());
                waitUntil(() -> store.lastAppliedWsSeq() > seqBefore
                        && store.messages().stream().anyMatch(m -> m.text().contains("我在这里")), 5000L);
            } finally {
                stdin.write("\n");
                stdin.flush();
            }
        } finally {
            if (!proc.waitFor(5, TimeUnit.SECONDS)) {
                proc.destroy();
                if (!proc.waitFor(2, TimeUnit.SECONDS)) {
                    proc.destroyForcibly();
                    assertTrue(proc.waitFor(2, TimeUnit.SECONDS));
                }
            }
        }
    }

    private static void waitUntil(java.util.function.BooleanSupplier cond, long timeoutMs) throws InterruptedException {
        long deadline = System.currentTimeMillis() + timeoutMs;
        while (System.currentTimeMillis() < deadline) {
            if (cond.getAsBoolean()) {
                return;
            }
            Thread.sleep(25L);
        }
        fail("Condition timed out after " + timeoutMs + "ms");
    }
}
