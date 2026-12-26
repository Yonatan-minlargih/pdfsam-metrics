import com.github.javaparser.JavaParser;
import com.github.javaparser.JavaToken;
import com.github.javaparser.ParserConfiguration;
import com.github.javaparser.ParseResult;
import com.github.javaparser.TokenRange;
import com.github.javaparser.ast.CompilationUnit;
import com.github.javaparser.ast.ImportDeclaration;
import com.github.javaparser.ast.Modifier;
import com.github.javaparser.ast.Node;
import com.github.javaparser.ast.body.*;
import com.github.javaparser.ast.expr.*;
import com.github.javaparser.ast.stmt.*;
import com.github.javaparser.ast.type.ClassOrInterfaceType;
import com.github.javaparser.ast.type.Type;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.util.*;
import java.util.stream.Stream;

/**
 * Real AST-based Java 21/25 static metrics analyzer using JavaParser 3.26.4.
 * Fixes every regex parser bug:
 *  - Handles Java records, enums, interfaces, sealed classes, nested types
 *  - Excludes module-info.java and package-info.java from class-level metrics
 *  - Captures package-private methods, constructors, annotated methods, enum constant overrides
 *  - Computes whole-program Halstead Software Science per Course Ch. 5 Slides 18-36
 *    (brackets, delimiters, terminators, keywords, and function calls as operators;
 *     B = E^(2/3) / 3000; T = E / 18)
 *  - Computes true CK metrics: WMC, DIT (with JDK/JavaFX depths), NOC, CBO (internal + total),
 *    RFC (name/arity incl. constructors), and LCOM* (instance fields only, shadowing-aware)
 *  - Computes Maintainability Index using avg per-method CC (both VS 0-100 & classic Oman-Hagemeister)
 */
public class AstAnalyzer {

    // Known external superclass inheritance depths from java.lang.Object
    private static final Map<String, Integer> KNOWN_EXT_DIT = Map.ofEntries(
        Map.entry("Object", 0),
        Map.entry("Application", 1),
        Map.entry("Throwable", 1),
        Map.entry("Exception", 2),
        Map.entry("RuntimeException", 3),
        Map.entry("IOException", 3),
        Map.entry("IllegalArgumentException", 4),
        Map.entry("IllegalStateException", 4),
        Map.entry("Event", 2),
        Map.entry("Node", 1),
        Map.entry("Parent", 2),
        Map.entry("Region", 3),
        Map.entry("Pane", 4),
        Map.entry("VBox", 5),
        Map.entry("HBox", 5),
        Map.entry("BorderPane", 5),
        Map.entry("GridPane", 5),
        Map.entry("StackPane", 5),
        Map.entry("FlowPane", 5),
        Map.entry("AnchorPane", 5),
        Map.entry("TilePane", 5),
        Map.entry("Control", 4),
        Map.entry("Labeled", 5),
        Map.entry("ButtonBase", 6),
        Map.entry("Button", 7),
        Map.entry("ToggleButton", 7),
        Map.entry("CheckBox", 7),
        Map.entry("RadioButton", 7),
        Map.entry("Label", 6),
        Map.entry("TextInputControl", 5),
        Map.entry("TextField", 6),
        Map.entry("PasswordField", 7),
        Map.entry("TextArea", 6),
        Map.entry("ComboBoxBase", 5),
        Map.entry("ComboBox", 6),
        Map.entry("TableView", 5),
        Map.entry("ListView", 5),
        Map.entry("TreeView", 5),
        Map.entry("TableCell", 7),
        Map.entry("ListCell", 7),
        Map.entry("Cell", 6),
        Map.entry("IndexedCell", 6),
        Map.entry("TableColumn", 2),
        Map.entry("TabPane", 5),
        Map.entry("ScrollPane", 5),
        Map.entry("TitledPane", 6),
        Map.entry("Accordion", 5),
        Map.entry("ToolBar", 5),
        Map.entry("Dialog", 1),
        Map.entry("Alert", 2),
        Map.entry("Stage", 2),
        Map.entry("Window", 1),
        Map.entry("MenuItem", 1),
        Map.entry("Menu", 2),
        Map.entry("ContextMenu", 3),
        Map.entry("PopupControl", 2),
        Map.entry("PopupWindow", 1),
        Map.entry("Tooltip", 3),
        Map.entry("Task", 2),
        Map.entry("Service", 1),
        Map.entry("Writer", 1),
        Map.entry("FilterWriter", 2),
        Map.entry("PropertyEditor", 1),
        Map.entry("DefaultTask", 1),
        Map.entry("SimpleObjectProperty", 4),
        Map.entry("SimpleStringProperty", 4),
        Map.entry("SimpleLongProperty", 4),
        Map.entry("SimpleBooleanProperty", 4),
        Map.entry("SimpleIntegerProperty", 4),
        Map.entry("Enum", 1),
        Map.entry("Record", 1)
    );

    private static final Set<String> OPERATOR_TOKENS = Set.of(
        // Keywords & control flow
        "if", "else", "for", "while", "do", "switch", "case", "default",
        "return", "break", "continue", "try", "catch", "finally", "throw", "throws",
        "new", "instanceof", "synchronized", "assert", "yield", "when",
        "class", "interface", "enum", "record", "extends", "implements", "permits",
        "public", "private", "protected", "static", "final", "abstract", "native",
        "strictfp", "transient", "volatile", "sealed", "non-sealed",
        "void", "boolean", "byte", "short", "int", "long", "float", "double", "char", "var",
        "this", "super", "package", "import",
        // Operators
        "+", "-", "*", "/", "%", "++", "--",
        "==", "!=", "<", ">", "<=", ">=",
        "&&", "||", "!",
        "&", "|", "^", "~", "<<", ">>", ">>>",
        "=", "+=", "-=", "*=", "/=", "%=", "&=", "|=", "^=", "<<=", ">>=", ">>>=",
        "?", ":", "->", "::", "@", "...",
        // Brackets, delimiters, terminators (Ch. 5 Slide 36)
        "(", ")", "{", "}", "[", "]", ";", ",", "."
    );

    static class FileRecord {
        String file;
        String module;
        String pkg;
        int sloc;
        int commentLines;
        int blankLines;
        int totalLines;
        boolean isModuleInfo;
        List<TypeRecord> types = new ArrayList<>();
        // Per-file Halstead counters
        Map<String, Integer> opCounts = new HashMap<>();
        Map<String, Integer> operandCounts = new HashMap<>();
        String cleanedForDup;
        String primaryKind;
        String primaryName;
        int parseErrors;
    }

    static class TypeRecord {
        String name;
        String fqn;
        String kind; // class, interface, enum, record
        String module;
        String pkg;
        String file;
        boolean nested;
        boolean isEnumConstantBody;
        List<String> parents = new ArrayList<>();
        List<String> interfaces = new ArrayList<>();
        Set<String> refTypes = new HashSet<>();
        int methods;
        int constructors;
        int callables;
        int instanceFields;
        int staticFields;
        int wmc;
        int maxMethodCc;
        double avgMethodCc;
        int dit;
        int noc;
        int cboInternal;
        int cboTotal;
        int rfc;
        double lcom;
        boolean lcomApplicable;
        int sloc;
        int commentLines;
        double miVs;
        double miClassic;
        double halsteadVolume;
    }

    static int[] countLines(String raw) {
        int sloc = 0, comment = 0, blank = 0;
        boolean inBlock = false;
        String[] lines = raw.split("\\r?\\n", -1);
        for (String l : lines) {
            String s = l.trim();
            if (s.isEmpty()) { blank++; continue; }
            if (inBlock) {
                comment++;
                if (s.contains("*/")) inBlock = false;
                continue;
            }
            if (s.startsWith("//")) { comment++; continue; }
            if (s.startsWith("/*")) {
                comment++;
                if (!s.contains("*/")) inBlock = true;
                continue;
            }
            sloc++;
        }
        return new int[]{sloc, comment, blank, lines.length};
    }

    static String cleanTypeName(String raw) {
        if (raw == null) return "";
        int lt = raw.indexOf('<');
        if (lt >= 0) raw = raw.substring(0, lt);
        int dot = raw.lastIndexOf('.');
        if (dot >= 0) raw = raw.substring(dot + 1);
        return raw.replace("[]", "").trim();
    }

    static int computeCC(Node callable) {
        int cc = 1;
        cc += callable.findAll(IfStmt.class).size();
        cc += callable.findAll(ForStmt.class).size();
        cc += callable.findAll(ForEachStmt.class).size();
        cc += callable.findAll(WhileStmt.class).size();
        cc += callable.findAll(DoStmt.class).size();
        cc += callable.findAll(CatchClause.class).size();
        cc += callable.findAll(ConditionalExpr.class).size();
        for (SwitchEntry se : callable.findAll(SwitchEntry.class)) {
            if (!se.getLabels().isEmpty()) {
                cc += se.getLabels().size();
            }
        }
        for (BinaryExpr be : callable.findAll(BinaryExpr.class)) {
            if (be.getOperator() == BinaryExpr.Operator.AND || be.getOperator() == BinaryExpr.Operator.OR) {
                cc++;
            }
        }
        return cc;
    }

    static void collectHalsteadFromCU(CompilationUnit cu, Map<String, Integer> ops, Map<String, Integer> operands) {
        // Collect method call names so they are counted as operators (Ch. 5 Slide 34)
        Set<String> callNames = new HashSet<>();
        for (MethodCallExpr mc : cu.findAll(MethodCallExpr.class)) {
            callNames.add(mc.getNameAsString());
        }
        // Track exact token positions of method call name nodes
        Set<String> callPosKeys = new HashSet<>();
        for (MethodCallExpr mc : cu.findAll(MethodCallExpr.class)) {
            mc.getName().getBegin().ifPresent(p -> callPosKeys.add(p.line + ":" + p.column));
        }

        Optional<TokenRange> trOpt = cu.getTokenRange();
        if (trOpt.isEmpty()) return;
        for (JavaToken tok : trOpt.get()) {
            JavaToken.Category cat = tok.getCategory();
            if (cat == JavaToken.Category.WHITESPACE_NO_EOL
                || cat == JavaToken.Category.EOL
                || cat == JavaToken.Category.COMMENT) {
                continue;
            }
            String text = tok.getText();
            if (text.isEmpty()) continue;

            if (cat == JavaToken.Category.LITERAL) {
                operands.merge(text, 1, Integer::sum);
            } else if (cat == JavaToken.Category.IDENTIFIER) {
                String posKey = tok.getRange().map(r -> r.begin.line + ":" + r.begin.column).orElse("");
                if (callPosKeys.contains(posKey)) {
                    ops.merge(text + "()", 1, Integer::sum);
                } else {
                    operands.merge(text, 1, Integer::sum);
                }
            } else {
                // Keywords, operators, separators, brackets, terminators
                ops.merge(text, 1, Integer::sum);
            }
        }
    }

    static Map<String, Object> computeHalsteadSummary(Map<String, Integer> ops, Map<String, Integer> operands) {
        long n1 = ops.size();
        long n2 = operands.size();
        long N1 = 0; for (int v : ops.values()) N1 += v;
        long N2 = 0; for (int v : operands.values()) N2 += v;
        long vocab = n1 + n2;
        long length = N1 + N2;
        double estLen = (n1 > 0 ? n1 * log2(n1) : 0.0) + (n2 > 0 ? n2 * log2(n2) : 0.0);
        double purityRatio = length > 0 ? estLen / length : 0.0;
        double volume = vocab > 1 ? length * log2(vocab) : 0.0;
        double difficulty = n2 > 0 ? (n1 / 2.0) * ((double) N2 / n2) : 0.0;
        double level = difficulty > 0 ? 1.0 / difficulty : 0.0;
        double intelContent = difficulty > 0 ? volume / difficulty : 0.0;
        double effort = volume * difficulty;
        double timeSec = effort / 18.0; // Halstead beta = 18 (Ch. 5 Slide 32)
        double bugs = effort > 0 ? Math.pow(effort, 2.0 / 3.0) / 3000.0 : 0.0; // Ch. 5 Slide 33

        Map<String, Object> m = new LinkedHashMap<>();
        m.put("n1", n1);
        m.put("n2", n2);
        m.put("N1", N1);
        m.put("N2", N2);
        m.put("vocabulary", vocab);
        m.put("length", length);
        m.put("estimated_length", round2(estLen));
        m.put("purity_ratio", round4(purityRatio));
        m.put("volume", round2(volume));
        m.put("difficulty", round2(difficulty));
        m.put("program_level", round6(level));
        m.put("intelligence_content", round2(intelContent));
        m.put("effort", round2(effort));
        m.put("programming_time_sec", round2(timeSec));
        m.put("programming_time_hours", round2(timeSec / 3600.0));
        m.put("estimated_bugs", round2(bugs));
        m.put("formula_note", "Ch. 5 Slides 18-36: brackets/delimiters/terminators/keywords/function calls as operators; B = E^(2/3) / 3000; T = E / 18 sec.");
        return m;
    }

    static double log2(double x) { return Math.log(x) / Math.log(2.0); }
    static double round2(double x) { return Math.round(x * 100.0) / 100.0; }
    static double round3(double x) { return Math.round(x * 1000.0) / 1000.0; }
    static double round4(double x) { return Math.round(x * 10000.0) / 10000.0; }
    static double round6(double x) { return Math.round(x * 1000000.0) / 1000000.0; }

    static void collectTypeRefs(Node root, Set<String> refs) {
        for (ClassOrInterfaceType t : root.findAll(ClassOrInterfaceType.class)) {
            refs.add(cleanTypeName(t.getNameAsString()));
        }
        for (ObjectCreationExpr oc : root.findAll(ObjectCreationExpr.class)) {
            refs.add(cleanTypeName(oc.getType().getNameAsString()));
        }
        for (CastExpr ce : root.findAll(CastExpr.class)) {
            refs.add(cleanTypeName(ce.getTypeAsString()));
        }
        for (InstanceOfExpr io : root.findAll(InstanceOfExpr.class)) {
            refs.add(cleanTypeName(io.getTypeAsString()));
        }
        for (MethodCallExpr mc : root.findAll(MethodCallExpr.class)) {
            mc.getScope().ifPresent(sc -> {
                if (sc instanceof NameExpr ne) {
                    String nm = ne.getNameAsString();
                    if (!nm.isEmpty() && Character.isUpperCase(nm.charAt(0))) {
                        refs.add(nm);
                    }
                }
            });
        }
        for (FieldAccessExpr fa : root.findAll(FieldAccessExpr.class)) {
            if (fa.getScope() instanceof NameExpr ne) {
                String nm = ne.getNameAsString();
                if (!nm.isEmpty() && Character.isUpperCase(nm.charAt(0))) {
                    refs.add(nm);
                }
            }
        }
    }

    static Set<String> collectShadowedNames(CallableDeclaration<?> cd) {
        Set<String> locals = new HashSet<>();
        for (Parameter p : cd.getParameters()) {
            locals.add(p.getNameAsString());
        }
        for (VariableDeclarator vd : cd.findAll(VariableDeclarator.class)) {
            locals.add(vd.getNameAsString());
        }
        return locals;
    }

    static boolean callableReferencesField(CallableDeclaration<?> cd, String fieldName) {
        // Explicit this.fieldName
        for (FieldAccessExpr fa : cd.findAll(FieldAccessExpr.class)) {
            if (fa.getNameAsString().equals(fieldName) && fa.getScope() instanceof ThisExpr) {
                return true;
            }
        }
        // Unqualified NameExpr not shadowed by a local or parameter
        Set<String> locals = collectShadowedNames(cd);
        if (locals.contains(fieldName)) return false;
        for (NameExpr ne : cd.findAll(NameExpr.class)) {
            if (ne.getNameAsString().equals(fieldName)) {
                return true;
            }
        }
        return false;
    }

    static String stripCommentsAndStringsForDup(CompilationUnit cu, String raw) {
        // Simple deterministic comment/string strip keeping line alignment
        return raw.replaceAll("\"\"\"[\\s\\S]*?\"\"\"", "\"\"")
                  .replaceAll("//[^\\n]*", "")
                  .replaceAll("/\\*[\\s\\S]*?\\*/", "");
    }

    static Map<String, Object> detectDuplication(List<FileRecord> files, int totalProdSloc, int windowLines) {
        Map<String, List<String>> hashToFiles = new HashMap<>();
        int totalComparable = 0;

        List<List<int[]>> lineNumsList = new ArrayList<>();
        List<List<String>> normLinesList = new ArrayList<>();
        List<String> relPaths = new ArrayList<>();

        for (FileRecord fr : files) {
            if (fr.isModuleInfo) continue;
            List<int[]> origNums = new ArrayList<>();
            List<String> norms = new ArrayList<>();
            String[] lines = fr.cleanedForDup.split("\\r?\\n", -1);
            for (int i = 0; i < lines.length; i++) {
                String s = lines[i].trim().replaceAll("\\s+", " ");
                if (s.length() < 6 || s.equals("{") || s.equals("}") || s.equals("};")
                    || s.startsWith("import ") || s.startsWith("package ")) {
                    continue;
                }
                origNums.add(new int[]{i + 1});
                norms.add(s);
            }
            totalComparable += norms.size();
            relPaths.add(fr.file);
            lineNumsList.add(origNums);
            normLinesList.add(norms);
            if (norms.size() < windowLines) continue;
            for (int i = 0; i <= norms.size() - windowLines; i++) {
                StringBuilder sb = new StringBuilder();
                for (int k = 0; k < windowLines; k++) {
                    if (k > 0) sb.append('\n');
                    sb.append(norms.get(i + k));
                }
                String key = sb.toString();
                hashToFiles.computeIfAbsent(key, _k -> new ArrayList<>()).add(fr.file + ":" + i);
            }
        }

        Set<String> dupKeys = new HashSet<>();
        for (Map.Entry<String, List<String>> e : hashToFiles.entrySet()) {
            if (e.getValue().size() > 1) dupKeys.add(e.getKey());
        }

        Map<String, Set<Integer>> dupMarks = new HashMap<>();
        for (int f = 0; f < relPaths.size(); f++) {
            List<String> norms = normLinesList.get(f);
            List<int[]> origNums = lineNumsList.get(f);
            String rp = relPaths.get(f);
            if (norms.size() < windowLines) continue;
            for (int i = 0; i <= norms.size() - windowLines; i++) {
                StringBuilder sb = new StringBuilder();
                for (int k = 0; k < windowLines; k++) {
                    if (k > 0) sb.append('\n');
                    sb.append(norms.get(i + k));
                }
                if (dupKeys.contains(sb.toString())) {
                    Set<Integer> marks = dupMarks.computeIfAbsent(rp, _k -> new HashSet<>());
                    for (int k = 0; k < windowLines; k++) {
                        marks.add(origNums.get(i + k)[0]);
                    }
                }
            }
        }

        int dupLines = 0;
        for (Set<Integer> s : dupMarks.values()) dupLines += s.size();
        double pctTotal = totalProdSloc > 0 ? (dupLines * 100.0 / totalProdSloc) : 0.0;
        double pctComp = totalComparable > 0 ? (dupLines * 100.0 / totalComparable) : 0.0;

        Map<String, Object> m = new LinkedHashMap<>();
        m.put("total_production_sloc", totalProdSloc);
        m.put("total_comparable_lines", totalComparable);
        m.put("duplicated_lines", dupLines);
        m.put("duplicated_blocks", dupKeys.size());
        m.put("duplication_pct", round2(pctTotal)); // SonarQube-comparable denominator (total SLOC)
        m.put("duplication_pct_total_sloc", round2(pctTotal));
        m.put("duplication_pct_comparable", round2(pctComp));
        m.put("window_lines", windowLines);
        m.put("files_with_duplicates", dupMarks.size());
        return m;
    }

    static double computeMiVs(double vol, double ccAvg, int loc) {
        if (loc <= 0 || vol <= 0) return 100.0;
        double raw = 171.0 - 5.2 * Math.log(vol) - 0.23 * ccAvg - 16.2 * Math.log(loc);
        return round2(Math.max(0.0, Math.min(100.0, raw * 100.0 / 171.0)));
    }

    static double computeMiClassic(double vol, double ccAvg, int loc, int commentLines) {
        if (loc <= 0 || vol <= 0) return 171.0;
        double total = loc + commentLines;
        double perCM = total > 0 ? (commentLines / total) : 0.0;
        double raw = 171.0 - 5.2 * Math.log(vol) - 0.23 * ccAvg - 16.2 * Math.log(loc) + 50.0 * Math.sin(Math.sqrt(2.4 * perCM));
        return round2(Math.max(0.0, raw));
    }

    // Minimal JSON writer (zero extra dependencies)
    static String jsonEsc(String s) {
        if (s == null) return "null";
        StringBuilder sb = new StringBuilder("\"");
        for (int i = 0; i < s.length(); i++) {
            char c = s.charAt(i);
            switch (c) {
                case '"' -> sb.append("\\\"");
                case '\\' -> sb.append("\\\\");
                case '\b' -> sb.append("\\b");
                case '\f' -> sb.append("\\f");
                case '\n' -> sb.append("\\n");
                case '\r' -> sb.append("\\r");
                case '\t' -> sb.append("\\t");
                default -> {
                    if (c < 0x20) sb.append(String.format("\\u%04x", (int) c));
                    else sb.append(c);
                }
            }
        }
        sb.append("\"");
        return sb.toString();
    }

    static String toJson(Object obj) {
        if (obj == null) return "null";
        if (obj instanceof String s) return jsonEsc(s);
        if (obj instanceof Number || obj instanceof Boolean) return obj.toString();
        if (obj instanceof Map<?, ?> map) {
            StringBuilder sb = new StringBuilder("{");
            boolean first = true;
            for (Map.Entry<?, ?> e : map.entrySet()) {
                if (!first) sb.append(",");
                first = false;
                sb.append(jsonEsc(String.valueOf(e.getKey()))).append(":").append(toJson(e.getValue()));
            }
            sb.append("}");
            return sb.toString();
        }
        if (obj instanceof Collection<?> col) {
            StringBuilder sb = new StringBuilder("[");
            boolean first = true;
            for (Object item : col) {
                if (!first) sb.append(",");
                first = false;
                sb.append(toJson(item));
            }
            sb.append("]");
            return sb.toString();
        }
        return jsonEsc(String.valueOf(obj));
    }

    public static void main(String[] args) throws IOException {
        if (args.length < 2) {
            System.err.println("Usage: AstAnalyzer <repo_path> <output_json>");
            System.exit(1);
        }
        Path repoPath = Path.of(args[0]).toAbsolutePath().normalize();
        Path outJson = Path.of(args[1]).toAbsolutePath().normalize();

        ParserConfiguration cfg = new ParserConfiguration()
            .setLanguageLevel(ParserConfiguration.LanguageLevel.JAVA_21)
            .setAttributeComments(true);
        JavaParser parser = new JavaParser(cfg);

        List<Path> javaFiles = new ArrayList<>();
        try (Stream<Path> walk = Files.walk(repoPath)) {
            walk.filter(p -> p.toString().endsWith(".java"))
                .filter(p -> {
                    String posix = repoPath.relativize(p).toString().replace('\\', '/');
                    return !posix.contains("/target/") && !posix.startsWith("target/")
                        && !posix.contains("/.git/") && !posix.contains("pdfsam-docs/")
                        && posix.contains("/src/main/java/");
                })
                .sorted()
                .forEach(javaFiles::add);
        }

        List<FileRecord> fileRecords = new ArrayList<>();
        Set<String> projectTypeNames = new HashSet<>();
        Map<String, List<String>> parentMap = new HashMap<>();
        Map<String, Integer> childrenCount = new HashMap<>();
        Map<String, Integer> wholeOps = new HashMap<>();
        Map<String, Integer> wholeOperands = new HashMap<>();

        int moduleInfoFiles = 0;
        int moduleInfoSloc = 0;
        int totalProdSloc = 0;
        int totalParseErrors = 0;

        // Pass 1: parse all files
        for (Path fp : javaFiles) {
            String raw = Files.readString(fp, StandardCharsets.UTF_8);
            String rel = repoPath.relativize(fp).toString().replace('\\', '/');
            String module = rel.contains("/") ? rel.substring(0, rel.indexOf('/')) : "root";
            String fname = fp.getFileName().toString();
            int[] lc = countLines(raw);

            FileRecord fr = new FileRecord();
            fr.file = rel;
            fr.module = module;
            fr.sloc = lc[0];
            fr.commentLines = lc[1];
            fr.blankLines = lc[2];
            fr.totalLines = lc[3];
            fr.isModuleInfo = fname.equals("module-info.java") || fname.equals("package-info.java");

            if (fr.isModuleInfo) {
                moduleInfoFiles++;
                moduleInfoSloc += fr.sloc;
                fileRecords.add(fr);
                continue;
            }
            totalProdSloc += fr.sloc;

            ParseResult<CompilationUnit> pr = parser.parse(raw);
            if (!pr.isSuccessful() || pr.getResult().isEmpty()) {
                // Retry with Java 17 / BLEEDING_EDGE fallback
                ParserConfiguration cfg2 = new ParserConfiguration()
                    .setLanguageLevel(ParserConfiguration.LanguageLevel.BLEEDING_EDGE)
                    .setAttributeComments(true);
                pr = new JavaParser(cfg2).parse(raw);
            }

            if (pr.getResult().isEmpty()) {
                fr.parseErrors = 1;
                totalParseErrors++;
                fr.cleanedForDup = raw;
                fileRecords.add(fr);
                continue;
            }
            CompilationUnit cu = pr.getResult().get();
            fr.pkg = cu.getPackageDeclaration().map(pd -> pd.getNameAsString()).orElse("");
            fr.cleanedForDup = stripCommentsAndStringsForDup(cu, raw);

            // Accumulate Halstead (both per-file and whole-program)
            collectHalsteadFromCU(cu, fr.opCounts, fr.operandCounts);
            for (var e : fr.opCounts.entrySet()) wholeOps.merge(e.getKey(), e.getValue(), Integer::sum);
            for (var e : fr.operandCounts.entrySet()) wholeOperands.merge(e.getKey(), e.getValue(), Integer::sum);

            Map<String, Object> fileHal = computeHalsteadSummary(fr.opCounts, fr.operandCounts);
            double fileVol = ((Number) fileHal.get("volume")).doubleValue();

            // Extract every TypeDeclaration (top-level + nested!)
            @SuppressWarnings({"rawtypes", "unchecked"})
            List<TypeDeclaration<?>> allTypes = (List) cu.findAll(TypeDeclaration.class);
            for (int ti = 0; ti < allTypes.size(); ti++) {
                TypeDeclaration<?> td = allTypes.get(ti);
                TypeRecord tr = new TypeRecord();
                tr.name = td.getNameAsString();
                tr.pkg = fr.pkg;
                tr.fqn = fr.pkg.isEmpty() ? tr.name : fr.pkg + "." + tr.name;
                tr.module = fr.module;
                tr.file = fr.file;
                tr.nested = td.isNestedType();

                if (td instanceof RecordDeclaration) {
                    tr.kind = "record";
                } else if (td instanceof EnumDeclaration) {
                    tr.kind = "enum";
                    tr.parents.add("Enum");
                } else if (td instanceof ClassOrInterfaceDeclaration cid) {
                    tr.kind = cid.isInterface() ? "interface" : "class";
                    for (ClassOrInterfaceType ext : cid.getExtendedTypes()) {
                        tr.parents.add(cleanTypeName(ext.getNameAsString()));
                    }
                    for (ClassOrInterfaceType imp : cid.getImplementedTypes()) {
                        tr.interfaces.add(cleanTypeName(imp.getNameAsString()));
                    }
                } else {
                    tr.kind = "annotation";
                }
                if (td instanceof RecordDeclaration rd) {
                    tr.parents.add("Record");
                    for (ClassOrInterfaceType imp : rd.getImplementedTypes()) {
                        tr.interfaces.add(cleanTypeName(imp.getNameAsString()));
                    }
                }
                if (td instanceof EnumDeclaration ed) {
                    for (ClassOrInterfaceType imp : ed.getImplementedTypes()) {
                        tr.interfaces.add(cleanTypeName(imp.getNameAsString()));
                    }
                }

                // Direct members only (don't double-count nested classes' members!)
                List<CallableDeclaration<?>> directCallables = new ArrayList<>();
                List<MethodDeclaration> directMethods = new ArrayList<>();
                List<ConstructorDeclaration> directCtors = new ArrayList<>();
                List<String> instanceFieldNames = new ArrayList<>();
                int staticFieldCount = 0;

                for (BodyDeclaration<?> member : td.getMembers()) {
                    if (member instanceof MethodDeclaration md) {
                        directMethods.add(md);
                        directCallables.add(md);
                    } else if (member instanceof ConstructorDeclaration cd) {
                        directCtors.add(cd);
                        directCallables.add(cd);
                    } else if (member instanceof FieldDeclaration fd) {
                        boolean isStatic = fd.isStatic();
                        for (VariableDeclarator vd : fd.getVariables()) {
                            if (isStatic) staticFieldCount++;
                            else instanceFieldNames.add(vd.getNameAsString());
                        }
                    }
                }
                // For enums, also count methods defined inside enum constant bodies
                if (td instanceof EnumDeclaration ed) {
                    for (EnumConstantDeclaration ecd : ed.getEntries()) {
                        for (BodyDeclaration<?> cb : ecd.getClassBody()) {
                            if (cb instanceof MethodDeclaration md) {
                                directMethods.add(md);
                                directCallables.add(md);
                            }
                        }
                    }
                }

                tr.methods = directMethods.size();
                tr.constructors = directCtors.size();
                tr.callables = directCallables.size();
                tr.instanceFields = instanceFieldNames.size();
                tr.staticFields = staticFieldCount;

                int wmc = 0;
                int maxCc = directCallables.isEmpty() ? 1 : 0;
                Set<String> invokedSigs = new HashSet<>();
                Set<String> ownMethodNames = new HashSet<>();
                for (MethodDeclaration md : directMethods) ownMethodNames.add(md.getNameAsString());

                for (CallableDeclaration<?> cd : directCallables) {
                    int cc = computeCC(cd);
                    wmc += cc;
                    if (cc > maxCc) maxCc = cc;
                    for (MethodCallExpr mc : cd.findAll(MethodCallExpr.class)) {
                        invokedSigs.add(mc.getNameAsString() + "/" + mc.getArguments().size());
                    }
                    for (ObjectCreationExpr oc : cd.findAll(ObjectCreationExpr.class)) {
                        invokedSigs.add("new:" + cleanTypeName(oc.getType().getNameAsString()) + "/" + oc.getArguments().size());
                    }
                }
                // Field initializer calls contribute to RFC
                for (BodyDeclaration<?> member : td.getMembers()) {
                    if (member instanceof FieldDeclaration fd) {
                        for (MethodCallExpr mc : fd.findAll(MethodCallExpr.class)) {
                            invokedSigs.add(mc.getNameAsString() + "/" + mc.getArguments().size());
                        }
                    }
                }

                tr.wmc = directCallables.isEmpty() ? 0 : wmc;
                tr.maxMethodCc = directCallables.isEmpty() ? 0 : maxCc;
                tr.avgMethodCc = directCallables.isEmpty() ? 0.0 : round2((double) wmc / directCallables.size());

                // RFC = M + distinct external method/ctor invocations
                Set<String> selfSigs = new HashSet<>();
                for (MethodDeclaration md : directMethods) {
                    selfSigs.add(md.getNameAsString() + "/" + md.getParameters().size());
                }
                invokedSigs.removeAll(selfSigs);
                tr.rfc = tr.callables + invokedSigs.size();

                // Henderson-Sellers LCOM* on INSTANCE fields only (excluding static constants like FORMATTER!)
                int mCount = directCallables.size();
                int aCount = instanceFieldNames.size();
                if (mCount <= 1 || aCount == 0 || tr.kind.equals("enum") || tr.kind.equals("record") || tr.kind.equals("interface")) {
                    tr.lcom = 0.0;
                    tr.lcomApplicable = false;
                } else {
                    int sumMu = 0;
                    for (String fn : instanceFieldNames) {
                        int mu = 0;
                        for (CallableDeclaration<?> cd : directCallables) {
                            if (callableReferencesField(cd, fn)) mu++;
                        }
                        sumMu += mu;
                    }
                    double avgMu = (double) sumMu / aCount;
                    double rawLcom = (avgMu - mCount) / (1.0 - mCount);
                    tr.lcom = round3(Math.max(0.0, Math.min(1.0, rawLcom)));
                    tr.lcomApplicable = true;
                }

                // Type references (exclude self)
                collectTypeRefs(td, tr.refTypes);
                tr.refTypes.remove(tr.name);
                tr.refTypes.remove("");

                // Line count of type declaration
                if (td.getRange().isPresent()) {
                    var rng = td.getRange().get();
                    tr.sloc = Math.max(1, rng.end.line - rng.begin.line + 1);
                } else {
                    tr.sloc = fr.sloc;
                }
                tr.commentLines = td.isTopLevelType() ? fr.commentLines : 0;

                // Use file-level SLOC & comment lines for top-level types to match cloc
                int miLoc = td.isTopLevelType() ? fr.sloc : tr.sloc;
                double miVol = td.isTopLevelType() ? fileVol : Math.max(1.0, fileVol * ((double) tr.sloc / Math.max(1, fr.sloc)));
                double miCc = tr.avgMethodCc > 0 ? tr.avgMethodCc : 1.0;
                tr.sloc = miLoc;
                tr.halsteadVolume = round2(miVol);
                tr.miVs = computeMiVs(miVol, miCc, miLoc);
                tr.miClassic = computeMiClassic(miVol, miCc, miLoc, tr.commentLines);

                projectTypeNames.add(tr.name);
                fr.types.add(tr);
            }

            if (!fr.types.isEmpty()) {
                fr.primaryKind = fr.types.get(0).kind;
                fr.primaryName = fr.types.get(0).name;
            }
            fileRecords.add(fr);
        }

        // Pass 2: Build inheritance map & compute DIT, NOC, CBO
        for (FileRecord fr : fileRecords) {
            for (TypeRecord tr : fr.types) {
                parentMap.put(tr.name, tr.parents);
                for (String par : tr.parents) {
                    if (projectTypeNames.contains(par)) {
                        childrenCount.merge(par, 1, Integer::sum);
                    }
                }
            }
        }

        List<TypeRecord> allTypeRecs = new ArrayList<>();
        List<TypeRecord> topLevelRecs = new ArrayList<>();
        for (FileRecord fr : fileRecords) {
            for (TypeRecord tr : fr.types) {
                allTypeRecs.add(tr);
                if (!tr.nested) topLevelRecs.add(tr);
            }
        }

        for (TypeRecord tr : allTypeRecs) {
            tr.dit = computeDit(tr.name, parentMap, projectTypeNames, new HashSet<>());
            tr.noc = childrenCount.getOrDefault(tr.name, 0);
            int internal = 0;
            for (String rt : tr.refTypes) {
                if (projectTypeNames.contains(rt)) internal++;
            }
            tr.cboInternal = internal;
            tr.cboTotal = tr.refTypes.size();
        }

        // Aggregate summary across TOP-LEVEL types (matches class-file granularity cleanly, excludes nested duplicates & module-info!)
        int n = Math.max(1, topLevelRecs.size());
        int totalMethods = 0, totalCtors = 0, totalCallables = 0, totalCc = 0, maxMethodCc = 0;
        double sumWmc = 0, sumDit = 0, sumNoc = 0, sumCbo = 0, sumCboTotal = 0, sumRfc = 0;
        double sumLcom = 0; int lcomCount = 0;
        double sumMiVs = 0, sumMiClassic = 0, minMiVs = 100.0;
        int maxWmc = 0, maxDitTopLevel = 0, maxDitAllTypes = 0, maxNoc = 0, maxCbo = 0, maxRfc = 0;
        String maxDitClass = "";
        String maxDitTopLevelClass = "";
        double maxLcom = 0.0;
        for (TypeRecord tr : allTypeRecs) {
            if (tr.dit > maxDitAllTypes) {
                maxDitAllTypes = tr.dit;
                maxDitClass = tr.name;
            }
        }
        int kindClass = 0, kindInterface = 0, kindEnum = 0, kindRecord = 0;
        for (TypeRecord tr : allTypeRecs) {
            switch (tr.kind) {
                case "class" -> kindClass++;
                case "interface" -> kindInterface++;
                case "enum" -> kindEnum++;
                case "record" -> kindRecord++;
            }
        }

        for (TypeRecord tr : topLevelRecs) {
            totalMethods += tr.methods;
            totalCtors += tr.constructors;
            totalCallables += tr.callables;
            totalCc += tr.wmc;
            maxMethodCc = Math.max(maxMethodCc, tr.maxMethodCc);
            sumWmc += tr.wmc; maxWmc = Math.max(maxWmc, tr.wmc);
            sumDit += tr.dit;
            if (tr.dit > maxDitTopLevel) {
                maxDitTopLevel = tr.dit;
                maxDitTopLevelClass = tr.name;
            }
            sumNoc += tr.noc; maxNoc = Math.max(maxNoc, tr.noc);
            sumCbo += tr.cboInternal; maxCbo = Math.max(maxCbo, tr.cboInternal);
            sumCboTotal += tr.cboTotal;
            sumRfc += tr.rfc; maxRfc = Math.max(maxRfc, tr.rfc);
            if (tr.lcomApplicable) {
                sumLcom += tr.lcom;
                lcomCount++;
                maxLcom = Math.max(maxLcom, tr.lcom);
            }
            sumMiVs += tr.miVs;
            sumMiClassic += tr.miClassic;
            minMiVs = Math.min(minMiVs, tr.miVs);
        }

        Map<String, Object> wholeHalstead = computeHalsteadSummary(wholeOps, wholeOperands);
        Map<String, Object> dup = detectDuplication(fileRecords, totalProdSloc, 8);

        // Module summary (top-level non-module-info files)
        Map<String, int[]> modInt = new HashMap<>();
        Map<String, double[]> modDbl = new HashMap<>();
        for (TypeRecord tr : topLevelRecs) {
            modInt.computeIfAbsent(tr.module, _k -> new int[3]);
            modDbl.computeIfAbsent(tr.module, _k -> new double[2]);
            modInt.get(tr.module)[0]++; // classes
            modInt.get(tr.module)[1] += tr.sloc;
            modInt.get(tr.module)[2] += tr.wmc;
            modDbl.get(tr.module)[0] += tr.cboInternal;
            modDbl.get(tr.module)[1] += tr.miVs;
        }
        List<Map<String, Object>> modulesOut = new ArrayList<>();
        List<String> modKeys = new ArrayList<>(modInt.keySet());
        modKeys.sort((a, b) -> Integer.compare(modInt.get(b)[1], modInt.get(a)[1]));
        for (String mk : modKeys) {
            int[] mi = modInt.get(mk);
            double[] md = modDbl.get(mk);
            Map<String, Object> row = new LinkedHashMap<>();
            row.put("module", mk);
            row.put("classes", mi[0]);
            row.put("sloc", mi[1]);
            row.put("wmc", mi[2]);
            row.put("avg_cbo", round2(md[0] / mi[0]));
            row.put("avg_mi", round2(md[1] / mi[0]));
            modulesOut.add(row);
        }

        // Class JSON rows (top-level types)
        List<Map<String, Object>> classRows = new ArrayList<>();
        for (TypeRecord tr : topLevelRecs) {
            Map<String, Object> row = new LinkedHashMap<>();
            row.put("name", tr.name);
            row.put("kind", tr.kind);
            row.put("package", tr.pkg);
            row.put("module", tr.module);
            row.put("file", tr.file);
            row.put("sloc", tr.sloc);
            row.put("methods", tr.methods);
            row.put("constructors", tr.constructors);
            row.put("callables", tr.callables);
            row.put("fields", tr.instanceFields);
            row.put("static_fields", tr.staticFields);
            row.put("cc_total", tr.wmc);
            row.put("cc_avg_method", tr.avgMethodCc);
            row.put("cc_max_method", tr.maxMethodCc);
            row.put("halstead_volume", tr.halsteadVolume);
            row.put("mi", tr.miVs);
            row.put("mi_classic", tr.miClassic);
            row.put("wmc", tr.wmc);
            row.put("dit", tr.dit);
            row.put("noc", tr.noc);
            row.put("cbo", tr.cboInternal);
            row.put("cbo_total", tr.cboTotal);
            row.put("rfc", tr.rfc);
            row.put("lcom", tr.lcom);
            row.put("lcom_applicable", tr.lcomApplicable);
            classRows.add(row);
        }

        // Hotspots: exclude trivial enums/records/interfaces from refactoring complexity hotspots
        List<Map<String, Object>> topComplex = classRows.stream()
            .filter(r -> "class".equals(r.get("kind")))
            .sorted((a, b) -> Integer.compare((int) b.get("wmc"), (int) a.get("wmc")))
            .limit(12).toList();
        List<Map<String, Object>> topCoupled = classRows.stream()
            .filter(r -> "class".equals(r.get("kind")))
            .sorted((a, b) -> Integer.compare((int) b.get("cbo"), (int) a.get("cbo")))
            .limit(12).toList();
        List<Map<String, Object>> lowestMi = classRows.stream()
            .filter(r -> "class".equals(r.get("kind")) && (int) r.get("sloc") >= 30)
            .sorted(Comparator.comparingDouble(a -> (double) a.get("mi")))
            .limit(12).toList();

        Map<String, Object> typeBreakdown = new LinkedHashMap<>();
        typeBreakdown.put("class", kindClass);
        typeBreakdown.put("interface", kindInterface);
        typeBreakdown.put("enum", kindEnum);
        typeBreakdown.put("record", kindRecord);

        Map<String, Object> complexity = new LinkedHashMap<>();
        complexity.put("total_cc", totalCc);
        complexity.put("avg_cc_per_method", round2((double) totalCc / Math.max(1, totalCallables)));
        complexity.put("avg_cc_per_class", round2(sumWmc / n));
        complexity.put("max_method_cc", maxMethodCc);
        complexity.put("halstead", wholeHalstead);
        complexity.put("halstead_total_volume", wholeHalstead.get("volume"));
        complexity.put("halstead_avg_volume", round2(((Number) wholeHalstead.get("volume")).doubleValue() / n));
        complexity.put("halstead_avg_difficulty", wholeHalstead.get("difficulty"));
        complexity.put("halstead_total_effort", wholeHalstead.get("effort"));
        complexity.put("halstead_estimated_bugs", wholeHalstead.get("estimated_bugs"));
        complexity.put("maintainability_index_avg", round2(sumMiVs / n));
        complexity.put("maintainability_index_classic_avg", round2(sumMiClassic / n));
        complexity.put("maintainability_index_min", round2(minMiVs));

        Map<String, Object> ck = new LinkedHashMap<>();
        ck.put("wmc_avg", round2(sumWmc / n));
        ck.put("wmc_max", maxWmc);
        ck.put("dit_avg", round2(sumDit / n));
        ck.put("dit_max", maxDitAllTypes);
        ck.put("dit_max_class", maxDitClass);
        ck.put("dit_max_top_level", maxDitTopLevel);
        ck.put("dit_max_top_level_class", maxDitTopLevelClass);
        ck.put("noc_avg", round2(sumNoc / n));
        ck.put("noc_max", maxNoc);
        ck.put("cbo_avg", round2(sumCbo / n));
        ck.put("cbo_max", maxCbo);
        ck.put("cbo_total_avg", round2(sumCboTotal / n));
        ck.put("rfc_avg", round2(sumRfc / n));
        ck.put("rfc_max", maxRfc);
        ck.put("lcom_avg", round3(lcomCount > 0 ? sumLcom / lcomCount : 0.0));
        ck.put("lcom_max", round3(maxLcom));
        ck.put("lcom_classes_measured", lcomCount);

        Map<String, Object> hotspots = new LinkedHashMap<>();
        hotspots.put("top_complex", topComplex);
        hotspots.put("top_coupled", topCoupled);
        hotspots.put("lowest_mi", lowestMi);

        Map<String, Object> summary = new LinkedHashMap<>();
        summary.put("tool", "javaparser-ast-3.26.4");
        summary.put("parse_errors", totalParseErrors);
        summary.put("files_analyzed", topLevelRecs.size());
        summary.put("module_info_files_excluded", moduleInfoFiles);
        summary.put("module_info_sloc_excluded", moduleInfoSloc);
        summary.put("total_source_files_scanned", javaFiles.size());
        summary.put("total_type_declarations", allTypeRecs.size());
        summary.put("top_level_types", topLevelRecs.size());
        summary.put("nested_types", allTypeRecs.size() - topLevelRecs.size());
        summary.put("type_breakdown", typeBreakdown);
        summary.put("total_methods", totalMethods);
        summary.put("total_constructors", totalCtors);
        summary.put("total_callables", totalCallables);
        summary.put("complexity", complexity);
        summary.put("ck_metrics", ck);
        summary.put("duplication", dup);
        summary.put("modules", modulesOut);
        summary.put("hotspots", hotspots);

        Map<String, Object> payload = new LinkedHashMap<>();
        payload.put("summary", summary);
        payload.put("classes", classRows);

        Files.createDirectories(outJson.getParent());
        Files.writeString(outJson, toJson(payload), StandardCharsets.UTF_8);
        System.out.println("OK: " + topLevelRecs.size() + " top-level types (" + allTypeRecs.size() + " total incl. nested), "
            + moduleInfoFiles + " module-info excluded, " + totalParseErrors + " parse errors.");
    }

    static int computeDit(String clsName, Map<String, List<String>> parentMap, Set<String> projectTypes, Set<String> seen) {
        if (!seen.add(clsName)) return 1;
        List<String> pars = parentMap.getOrDefault(clsName, List.of());
        if (pars.isEmpty()) {
            return KNOWN_EXT_DIT.getOrDefault(clsName, 1);
        }
        int best = 1;
        for (String par : pars) {
            if (projectTypes.contains(par)) {
                best = Math.max(best, 1 + computeDit(par, parentMap, projectTypes, seen));
            } else if (KNOWN_EXT_DIT.containsKey(par)) {
                best = Math.max(best, 1 + KNOWN_EXT_DIT.get(par));
            } else {
                best = Math.max(best, 2); // Object -> unknown external superclass -> this
            }
        }
        return best;
    }
}
