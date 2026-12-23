import com.sun.source.tree.*;
import com.sun.source.util.*;
import java.io.File;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.*;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import javax.lang.model.element.*;
import javax.lang.model.type.*;
import javax.lang.model.util.ElementFilter;
import javax.tools.*;

/**
 * Splits one Java package into several. The compiler itself says which class uses what of which other class, so
 * exactly the members that another package needs become public, and exactly the imports that are missing appear.
 *
 * java Packages.java ROOT PACKAGE CLASSPATH LIST OUT
 *   ROOT  the folder that the paths of LIST start from
 *   LIST  lines "old path TAB new path TAB new package TAB own or guest"; errors in a guest do not count
 *   OUT   an empty folder for the new texts, under the new paths
 */
public class Packages {
    static final class Unit {
        CompilationUnitTree tree;
        String text, place, target;
        final TreeMap<Long, Edit> edits = new TreeMap<>();
        final TreeSet<String> imports = new TreeSet<>();
        final Set<String> imported = new HashSet<>();
    }

    record Edit(long end, String text) {}

    static final Map<String, String> PLACE = new HashMap<>();              // simple name of a class -> its new package
    static final Map<TypeElement, Unit> OF = new HashMap<>();
    static final Map<Element, Tree> DECLARED = new HashMap<>();
    static final Map<Element, Unit> WHERE = new HashMap<>();
    static final Set<Element> OPEN = new LinkedHashSet<>();
    static final Deque<Element> PENDING = new ArrayDeque<>();
    static final Map<ExecutableElement, List<ExecutableElement>> OVERRIDERS = new HashMap<>();
    static JavacTask task;
    static Trees trees;
    static String old;

    public static void main(String[] args) throws IOException {
        Path root = Path.of(args[0]), out = Path.of(args[4]);
        old = args[1];
        Map<File, String[]> rows = new LinkedHashMap<>();
        for (String line : Files.readAllLines(Path.of(args[3]))) {
            String[] row = line.split("\t");
            rows.put(root.resolve(row[0]).toFile().getCanonicalFile(), row);
        }
        JavaCompiler compiler = ToolProvider.getSystemJavaCompiler();
        StandardJavaFileManager files = compiler.getStandardFileManager(null, null, StandardCharsets.UTF_8);
        DiagnosticCollector<JavaFileObject> problems = new DiagnosticCollector<>();
        List<String> options = List.of("-proc:none", "-nowarn", "-implicit:none", "-cp", args[2]);
        task = (JavacTask) compiler.getTask(null, files, problems, options, null, files.getJavaFileObjectsFromFiles(rows.keySet()));
        trees = Trees.instance(task);
        List<Unit> units = new ArrayList<>();
        for (CompilationUnitTree tree : task.parse()) {
            Unit unit = new Unit();
            String[] row = rows.get(new File(tree.getSourceFile().toUri()).getCanonicalFile());
            unit.tree = tree;
            unit.text = tree.getSourceFile().getCharContent(true).toString();
            unit.target = row[1];
            unit.place = row[2];
            units.add(unit);
            for (Tree type : tree.getTypeDecls())
                if (type instanceof ClassTree named) PLACE.put(named.getSimpleName().toString(), unit.place);
        }
        task.analyze();
        boolean broken = false;
        for (Diagnostic<?> problem : problems.getDiagnostics())
            if (problem.getKind() == Diagnostic.Kind.ERROR && !(problem.getSource() instanceof JavaFileObject file
                    && rows.get(new File(file.toUri()).getCanonicalFile())[3].equals("guest"))) {
                System.err.println(problem);
                broken = true;
            }
        if (broken) System.exit(1);

        for (Unit unit : units) new Declarations(unit).scan(unit.tree, null);
        overrides();
        for (Unit unit : units) new Uses(unit).scan(unit.tree, null);
        while (!PENDING.isEmpty()) follow(PENDING.pop());
        for (Element element : OPEN) publish(element);
        for (Unit unit : units) {
            Path target = out.resolve(unit.target);
            Files.createDirectories(target.getParent());
            Files.writeString(target, unit.place.equals(old) && unit.edits.isEmpty() && unit.imports.isEmpty() ? unit.text : text(unit));
        }
        System.out.println(units.size() + " classes, " + OPEN.size() + " of their members are public for another package");
    }

    // what is where --------------------------------------------------------

    static final class Declarations extends TreePathScanner<Void, Void> {
        final Unit unit;

        Declarations(Unit unit) { this.unit = unit; }

        void note(Tree tree) {
            Element element = trees.getElement(getCurrentPath());
            if (element == null) return;
            DECLARED.put(element, tree);
            WHERE.put(element, unit);
            if (element instanceof TypeElement type && type.getNestingKind() == NestingKind.TOP_LEVEL) OF.put(type, unit);
        }

        @Override public Void visitClass(ClassTree tree, Void none) { note(tree); return super.visitClass(tree, none); }
        @Override public Void visitMethod(MethodTree tree, Void none) { note(tree); return super.visitMethod(tree, none); }
        @Override public Void visitVariable(VariableTree tree, Void none) { note(tree); return super.visitVariable(tree, none); }
    }

    static TypeElement outermost(Element element) {
        TypeElement last = null;
        for (Element at = element; at != null; at = at.getEnclosingElement()) if (at instanceof TypeElement type) last = type;
        return last;
    }

    static Unit home(Element element) {
        TypeElement type = outermost(element);
        return type == null ? null : OF.get(type);
    }

    /** Which methods replace which: a wider one makes all of them wider. */
    static void overrides() {
        for (Element element : DECLARED.keySet()) {
            if (!(element instanceof TypeElement type)) continue;
            for (ExecutableElement method : ElementFilter.methodsIn(type.getEnclosedElements()))
                for (TypeElement above : ancestors(type))
                    for (ExecutableElement other : ElementFilter.methodsIn(above.getEnclosedElements()))
                        if (task.getElements().overrides(method, other, type)) {
                            OVERRIDERS.computeIfAbsent(other, key -> new ArrayList<>()).add(method);
                            // Without this the compiler would take two methods of one name for strangers.
                            if (!home(other).place.equals(home(method).place)) open(other);
                        }
            if (type.getSuperclass() instanceof DeclaredType above && home(above.asElement()) != null
                    && !home(above.asElement()).place.equals(home(type).place))
                for (ExecutableElement maker : ElementFilter.constructorsIn(above.asElement().getEnclosedElements()))
                    if (maker.getParameters().isEmpty()) open(maker);
        }
    }

    static List<TypeElement> ancestors(TypeElement type) {
        List<TypeElement> found = new ArrayList<>();
        for (TypeMirror above : task.getTypes().directSupertypes(type.asType()))
            if (above instanceof DeclaredType declared && home(declared.asElement()) != null) {
                found.add((TypeElement) declared.asElement());
                found.addAll(ancestors((TypeElement) declared.asElement()));
            }
        return found;
    }

    // who needs what -------------------------------------------------------

    static final class Uses extends TreePathScanner<Void, Void> {
        final Unit unit;

        Uses(Unit unit) { this.unit = unit; }

        void use(Element element) {
            if (element == null || element instanceof PackageElement) return;
            Unit other = home(element);
            if (other == null || other.place.equals(unit.place)) return;
            for (Element at = element; at != null && !(at instanceof PackageElement); at = at.getEnclosingElement()) open(at);
        }

        void type(TypeMirror type) {
            if (type instanceof DeclaredType declared) {
                use(declared.asElement());
                for (TypeMirror argument : declared.getTypeArguments()) type(argument);
            } else if (type instanceof ArrayType array) type(array.getComponentType());
        }

        @Override public Void visitImport(ImportTree tree, Void none) {
            String name = tree.getQualifiedIdentifier().toString();
            if (name.startsWith(old + ".")) {
                String[] parts = name.substring(old.length() + 1).split("\\.");
                unit.imported.add(parts[parts.length - 1]);
                Element element = trees.getElement(new TreePath(getCurrentPath(), tree.getQualifiedIdentifier()));
                if (element != null) use(element);
                else for (TypeElement top : OF.keySet()) if (top.getSimpleName().contentEquals(parts[0])) {
                    use(top);
                    for (Element inside : top.getEnclosedElements())
                        if (parts.length > 1 && inside.getSimpleName().contentEquals(parts[1])) use(inside);
                }
            }
            return null;
        }

        @Override public Void visitIdentifier(IdentifierTree tree, Void none) {
            Element element = trees.getElement(getCurrentPath());
            use(element);
            if (element instanceof TypeElement type && type.getNestingKind() == NestingKind.TOP_LEVEL) {
                Unit other = OF.get(type);
                if (other != null && !other.place.equals(unit.place)) unit.imports.add(other.place + "." + type.getSimpleName());
            }
            type(trees.getTypeMirror(getCurrentPath()));
            return super.visitIdentifier(tree, none);
        }

        @Override public Void visitMemberSelect(MemberSelectTree tree, Void none) {
            use(trees.getElement(getCurrentPath()));
            type(trees.getTypeMirror(new TreePath(getCurrentPath(), tree.getExpression())));
            return super.visitMemberSelect(tree, none);
        }

        @Override public Void visitMemberReference(MemberReferenceTree tree, Void none) {
            use(trees.getElement(getCurrentPath()));
            type(trees.getTypeMirror(getCurrentPath()));
            return super.visitMemberReference(tree, none);
        }

        @Override public Void visitLambdaExpression(LambdaExpressionTree tree, Void none) {
            type(trees.getTypeMirror(getCurrentPath()));
            return super.visitLambdaExpression(tree, none);
        }

        @Override public Void visitNewClass(NewClassTree tree, Void none) {
            Element maker = trees.getElement(getCurrentPath());
            // The constructor of an anonymous class is its own; the one that runs belongs to the class it extends.
            if (maker != null && maker.getEnclosingElement() instanceof TypeElement made && made.getNestingKind() == NestingKind.ANONYMOUS
                    && made.getSuperclass() instanceof DeclaredType above)
                for (ExecutableElement option : ElementFilter.constructorsIn(above.asElement().getEnclosedElements()))
                    if (option.getParameters().size() == tree.getArguments().size()) use(option);
            use(maker);
            return super.visitNewClass(tree, none);
        }

        @Override public Void visitMethodInvocation(MethodInvocationTree tree, Void none) {
            use(trees.getElement(getCurrentPath()));
            type(trees.getTypeMirror(getCurrentPath()));
            return super.visitMethodInvocation(tree, none);
        }
    }

    static void open(Element element) {
        if (element == null || !DECLARED.containsKey(element) || element.getModifiers().contains(Modifier.PRIVATE)) return;
        if (element.getKind() == ElementKind.PARAMETER || element.getKind() == ElementKind.LOCAL_VARIABLE
                || element.getKind() == ElementKind.ENUM_CONSTANT) return;
        if (OPEN.add(element)) PENDING.add(element);
    }

    /** Whoever sees a member sees the types that it speaks of. */
    static void follow(Element element) {
        if (element instanceof ExecutableElement method) {
            spoken(method.getReturnType(), element);
            for (VariableElement parameter : method.getParameters()) spoken(parameter.asType(), element);
            for (TypeMirror thrown : method.getThrownTypes()) spoken(thrown, element);
            for (ExecutableElement other : OVERRIDERS.getOrDefault(method, List.of())) open(other);
        } else if (element instanceof VariableElement) spoken(element.asType(), element);
        else if (element instanceof TypeElement type) {
            // A public class without a written constructor has a public one already.
            for (TypeElement above : ancestors(type)) open(above);
        }
    }

    static void spoken(TypeMirror type, Element of) {
        if (type instanceof DeclaredType declared) {
            Element element = declared.asElement();
            if (home(element) != null)
                for (Element at = element; at != null && !(at instanceof PackageElement); at = at.getEnclosingElement()) open(at);
            for (TypeMirror argument : declared.getTypeArguments()) spoken(argument, of);
        } else if (type instanceof ArrayType array) spoken(array.getComponentType(), of);
    }

    // the new text ---------------------------------------------------------

    static void publish(Element element) {
        // The compiler writes the constructor that is missing, as public as its class.
        if (element.getModifiers().contains(Modifier.PUBLIC)
                || task.getElements().getOrigin(element) == javax.lang.model.util.Elements.Origin.MANDATED) return;
        Tree tree = DECLARED.get(element);
        Unit unit = WHERE.get(element);
        ModifiersTree modifiers = tree instanceof ClassTree type ? type.getModifiers()
                : tree instanceof MethodTree method ? method.getModifiers() : ((VariableTree) tree).getModifiers();
        SourcePositions positions = trees.getSourcePositions();
        long start = positions.getStartPosition(unit.tree, tree);
        for (AnnotationTree note : modifiers.getAnnotations()) start = Math.max(start, positions.getEndPosition(unit.tree, note));
        while (Character.isWhitespace(unit.text.charAt((int) start))) start++;
        if (modifiers.getFlags().contains(Modifier.PROTECTED)) {
            int at = unit.text.indexOf("protected", (int) start);
            unit.edits.put((long) at, new Edit(at + 9, "public"));
        } else unit.edits.put(start, new Edit(start, "public "));
    }

    static String text(Unit unit) {
        String text = unit.text;
        StringBuilder result = new StringBuilder(text);
        for (Map.Entry<Long, Edit> edit : unit.edits.descendingMap().entrySet())
            result.replace(edit.getKey().intValue(), (int) edit.getValue().end(), edit.getValue().text());
        text = result.toString();
        // Names in full, in imports and in code. A text in quotes stays: it can be the name of a component.
        Matcher full = Pattern.compile("\"(?:\\\\.|[^\"\\\\\n])*\"|(?<![\\w.])" + Pattern.quote(old) + "\\.([A-Z]\\w*)").matcher(text);
        text = full.replaceAll(found -> Matcher.quoteReplacement(
                found.group(1) != null && PLACE.containsKey(found.group(1)) ? PLACE.get(found.group(1)) + "." + found.group(1) : found.group()));
        text = Pattern.compile("(?m)^package " + Pattern.quote(old) + ";").matcher(text)
                .replaceFirst(Matcher.quoteReplacement("package " + unit.place + ";"));
        TreeSet<String> missing = new TreeSet<>();
        for (String name : unit.imports) if (!Pattern.compile("(?m)^import " + Pattern.quote(name) + ";").matcher(text).find()) missing.add(name);
        // An import of a class of the same package says nothing.
        text = Pattern.compile("(?m)^import " + Pattern.quote(unit.place) + "\\.[A-Z]\\w*;\n").matcher(text).replaceAll("");
        if (missing.isEmpty()) return text;
        StringBuilder lines = new StringBuilder();
        for (String name : missing) lines.append("import ").append(name).append(";\n");
        Matcher last = Pattern.compile("(?m)^import (?!static)[^\n]*\n").matcher(text);
        int at = -1;
        while (last.find()) at = last.end();
        if (at < 0) {
            Matcher head = Pattern.compile("(?m)^package [^\n]*\n").matcher(text);
            if (!head.find()) throw new IllegalStateException(unit.target + " has no package");
            return text.substring(0, head.end()) + "\n" + lines + text.substring(head.end());
        }
        return text.substring(0, at) + lines + text.substring(at);
    }
}
