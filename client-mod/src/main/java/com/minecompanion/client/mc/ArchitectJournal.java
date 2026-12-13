package com.minecompanion.client.mc;

import com.minecompanion.client.mc.ArchitectService.Bounds;
import com.minecompanion.client.mc.ArchitectService.Change;
import com.minecompanion.client.mc.ArchitectService.Pos;
import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.DataInputStream;
import java.io.DataOutputStream;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.channels.FileChannel;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.nio.file.attribute.PosixFilePermissions;
import java.security.GeneralSecurityException;
import java.security.MessageDigest;
import java.security.SecureRandom;
import java.util.ArrayList;
import java.util.List;
import java.util.Set;
import java.util.UUID;
import java.util.function.Consumer;
import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;

/**
 * Private, append-only receipts for successful CAS batches. Only a random 32-byte
 * marker travels with a world. No record in the world can grant a rollback by itself.
 */
final class ArchitectJournal {
    private static final long MAX_BYTES = 128L * 1024 * 1024;
    private static final int MAX_RECORD = 65536;
    private static final LinkOption NO_FOLLOW = LinkOption.NOFOLLOW_LINKS;
    private final Path marker;
    private final Path secret;
    private final Path ledger;
    private final byte[] context;
    private byte[] signingKey;
    private byte[] tail;
    private long length;

    record Receipt(String plan, String dimension, Bounds bounds, int count, boolean rollback,
                   List<Change> changes) {}

    ArchitectJournal(Path home, Path directory, String save, UUID owner) {
        if (!save.matches("[a-f0-9]{64}")) throw new IllegalArgumentException("Bad save key");
        marker = directory.resolve(".minecompanion-architect-v1");
        secret = home.resolve("architect-v1.key");
        ledger = home.resolve("architect-v1-" + save + ".ledger");
        context = ("MineCompanion/architect/v1/26.1/" + save + "/" + owner)
                .getBytes(StandardCharsets.US_ASCII);
    }

    private static void require(boolean condition) throws IOException {
        if (!condition) throw new IOException("Invalid Architect journal");
    }

    private static byte[] sign(byte[] key, byte[] first, byte[] second) throws IOException {
        try {
            var mac = Mac.getInstance("HmacSHA256");
            mac.init(new SecretKeySpec(key, "HmacSHA256"));
            mac.update(first);
            return mac.doFinal(second);
        } catch (GeneralSecurityException unavailable) {
            throw new IOException(unavailable);
        }
    }

    private static void create(Path path, byte[] content) throws IOException {
        require(!Files.isSymbolicLink(path.getParent()));
        var mode = Set.of(StandardOpenOption.CREATE_NEW, StandardOpenOption.WRITE);
        if (path.getFileSystem().supportedFileAttributeViews().contains("posix")) {
            var perm = PosixFilePermissions.asFileAttribute(
                    PosixFilePermissions.fromString("rw-------"));
            try (var file = FileChannel.open(path, mode, perm)) {
                write(file, ByteBuffer.wrap(content));
            }
        } else {
            try (var file = FileChannel.open(path, mode)) {
                write(file, ByteBuffer.wrap(content));
            }
        }
    }

    private static void write(FileChannel file, ByteBuffer bytes) throws IOException {
        while (bytes.hasRemaining()) file.write(bytes);
        file.force(true);
    }

    private static void privateFile(Path path) throws IOException {
        require(!Files.isSymbolicLink(path.getParent()) && Files.isRegularFile(path, NO_FOLLOW));
        if (path.getFileSystem().supportedFileAttributeViews().contains("posix")) {
            var perms = Files.getPosixFilePermissions(path, NO_FOLLOW);
            require(PosixFilePermissions.toString(perms).endsWith("------"));
        }
    }

    private static byte[] key(Path path, boolean initialize) throws IOException {
        if (initialize && Files.notExists(path, NO_FOLLOW)) {
            var bytes = new byte[32];
            new SecureRandom().nextBytes(bytes);
            create(path, bytes);
        }
        privateFile(path);
        try (var input = Files.newInputStream(path, NO_FOLLOW)) {
            byte[] bytes = input.readNBytes(33);
            require(bytes.length == 32);
            return bytes;
        }
    }

    private byte[] bind(boolean initialize) throws IOException {
        return sign(key(secret, initialize), context, key(marker, initialize));
    }

    /** Called on the file worker at world discovery. Never creates or repairs files. */
    void replay(Consumer<Receipt> consumer) throws IOException {
        if (Files.notExists(marker, NO_FOLLOW) && Files.notExists(ledger, NO_FOLLOW)) return;
        signingKey = bind(false);
        tail = sign(signingKey, context, new byte[0]);
        privateFile(ledger);
        long size = Files.size(ledger);
        require(size >= 32 && size <= MAX_BYTES);
        try (var in = new DataInputStream(Files.newInputStream(ledger, NO_FOLLOW))) {
            require(MessageDigest.isEqual(tail, in.readNBytes(32)));
            length = 32;
            while (length < size) {
                int format = in.readInt();
        int n = Math.abs(format);
                require(n > 0 && n <= MAX_RECORD && length + n + 36L <= size);
                byte[] body = in.readNBytes(n);
                tail = sign(signingKey, tail, body);
                require(MessageDigest.isEqual(tail, in.readNBytes(32)));
                consumer.accept(decode(body));
                length += n + 36L;
            }
            require(in.read() == -1);
        }
    }

    /** First write access follows approval. An existing but incomplete pair is not adopted. */
    void prepare() throws IOException {
        if (signingKey == null) {
            require(Files.notExists(marker, NO_FOLLOW) && Files.notExists(ledger, NO_FOLLOW));
            signingKey = bind(true);
            tail = sign(signingKey, context, new byte[0]);
            create(ledger, tail);
            length = tail.length;
        }
        require(MessageDigest.isEqual(signingKey, bind(false)));
        privateFile(ledger);
        require(Files.size(ledger) == length);
    }

    void append(Receipt receipt) throws IOException {
        byte[] body = encode(receipt);
        require(body.length <= MAX_RECORD && length + body.length + 36L <= MAX_BYTES);
        byte[] mac = sign(signingKey, tail, body);
        ByteBuffer frame = ByteBuffer.allocate(36 + body.length);
        frame.putInt(body.length).put(body).put(mac).flip();
        privateFile(ledger);
        try (var output = FileChannel.open(ledger, StandardOpenOption.APPEND, NO_FOLLOW)) {
            require(output.size() == length);
            write(output, frame);
        }
        tail = mac;
        length += body.length + 36L;
    }

    private static byte[] encode(Receipt record) throws IOException {
        var bytes = new ByteArrayOutputStream();
        var out = new DataOutputStream(bytes);
        out.writeUTF(record.plan);
        out.writeUTF(record.dimension);
        var min = record.bounds.min();
        for (int value : min.vector()) out.writeInt(value);
        for (int value : record.bounds.max().vector()) out.writeInt(value);
        out.writeInt(record.count);
        out.writeBoolean(record.rollback);
        // v1 (positive count) receipts imply air. Negative counts add the exact preimage.
        boolean terrain = record.changes.stream().anyMatch(change ->
                !(record.rollback ? change.after() : change.before()).equals("air"));
        out.writeInt(terrain ? -record.changes.size() : record.changes.size());
        for (var change : record.changes) {
            out.writeShort(change.pos().x() - min.x());
            out.writeShort(change.pos().y() - min.y());
            out.writeShort(change.pos().z() - min.z());
            out.writeUTF(record.rollback ? change.before() : change.after());
            if (terrain) out.writeUTF(record.rollback ? change.after() : change.before());
        }
        return bytes.toByteArray();
    }

    private static Receipt decode(byte[] body) throws IOException {
        var in = new DataInputStream(new ByteArrayInputStream(body));
        String plan = in.readUTF(), dimension = in.readUTF();
        Pos min = new Pos(in.readInt(), in.readInt(), in.readInt());
        Bounds bounds = new Bounds(min, new Pos(in.readInt(), in.readInt(), in.readInt()));
        int count = in.readInt();
        boolean rollback = in.readBoolean();
        int format = in.readInt();
        int n = Math.abs(format);
        require(n >= 1 && n <= 256);
        List<Change> changes = new ArrayList<>(n);
        for (int i = 0; i < n; i++) {
            Pos p = new Pos(min.x() + in.readUnsignedShort(), min.y() + in.readUnsignedShort(),
                    min.z() + in.readUnsignedShort());
            String block = in.readUTF();
            String original = format < 0 ? in.readUTF() : "air";
            changes.add(rollback ? new Change(p, block, original) : new Change(p, original, block));
        }
        require(in.read() == -1);
        return new Receipt(plan, dimension, bounds, count, rollback, changes);
    }
}
