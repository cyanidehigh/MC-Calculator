import java.nio.file.*;
import java.util.jar.JarFile;
import org.objectweb.asm.*;

// Compile-only equivalent of Forge 47's BlockEntitySupplier access transformer.
// Only the mod package is included in the release jar.
class ForgeAccess {
    public static void main(String[] args) throws Exception {
        String type = "net/minecraft/world/level/block/entity/BlockEntityType";
        String supplier = type + "$BlockEntitySupplier";
        try (var jar = new JarFile(args[0])) {
            for (String name : new String[]{type, supplier, type + "$Builder"}) {
                var reader = new ClassReader(jar.getInputStream(jar.getJarEntry(name + ".class")));
                var writer = new ClassWriter(reader, 0);
                reader.accept(new ClassVisitor(Opcodes.ASM9, writer) {
                    @Override public void visit(int v, int flags, String n, String sig, String parent, String[] interfaces) {
                        super.visit(v, supplier.equals(n) ? flags | Opcodes.ACC_PUBLIC : flags, n, sig, parent, interfaces);
                    }
                    @Override public void visitInnerClass(String n, String outer, String inner, int flags) {
                        super.visitInnerClass(n, outer, inner, supplier.equals(n) ? flags | Opcodes.ACC_PUBLIC : flags);
                    }
                }, 0);
                Path file = Path.of(args[1], name + ".class");
                Files.createDirectories(file.getParent());
                Files.write(file, writer.toByteArray());
            }
        }
    }
}
