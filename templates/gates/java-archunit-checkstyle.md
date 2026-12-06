# Java 目标仓可执行门禁模板

> 原则：能用编译器、ArchUnit、Checkstyle、SpotBugs 100% 拦住的规范，**一律接入目标仓 `quality_gate_cmd`，删除对应提示词散文**（零上下文税、100% 不忘）。

## 1. 接入 `.agent/profile.md`
```markdown
- `quality_gate_cmd`: `mvn -q test-compile checkstyle:check spotbugs:check test -Dtest=*ArchTest -DfailIfNoTests=false`
```

## 2. ArchUnit 架构硬约束（JUnit 5 骨架）
```java
@AnalyzeClasses(packages = "com.example.app")
class ArchitectureArchTest {
  // 1) 严格分层：Controller 不得直调 Mapper/Repository
  @ArchTest static final ArchRule LAYER_RULE = layeredArchitecture()
      .consideringOnlyDependenciesInLayers()
      .layer("Controller").definedBy("..controller..")
      .layer("Service").definedBy("..service..")
      .layer("Repo").definedBy("..mapper..", "..repository..")
      .whereLayer("Controller").mayNotBeAccessedByAnyLayer()
      .whereLayer("Repo").mayOnlyBeAccessedByLayers("Service");

  // 2) 禁止字段注入（统一构造器注入以利 Seam 单测）
  @ArchTest static final ArchRule NO_FIELD_INJECTION =
      GeneralCodingRules.NO_CLASSES_SHOULD_USE_FIELD_INJECTION;

  // 3) 禁止 System.out / e.printStackTrace 裸打印
  @ArchTest static final ArchRule NO_STD_STREAMS =
      GeneralCodingRules.NO_CLASSES_SHOULD_ACCESS_STANDARD_STREAMS;

  // 4) 禁止循环依赖（包级）
  @ArchTest static final ArchRule NO_CYCLES =
      slices().matching("com.example.app.(*)..").should().beFreeOfCycles();
}
```

## 3. Checkstyle + SpotBugs 高频替代项

| 常见废话提示词（直接删） | 替换为机械门禁规则 |
| :--- | :--- |
| “不要写空 catch 块” | Checkstyle `EmptyCatchBlock`（`exceptionVariableName = expected\|ignore`） |
| “不要用 `float`/`double` 算钱” | SpotBugs / ErrorProne `BigDecimal` 检查 + 自定义正则/ArchUnit 禁金额类浮点字段 |
| “不要出现 `select *` 或 `${}`” | MyBatis XML 单测/Checkstyle `RegexpSingleline` 拦截 `\$\{`（配白名单） |
| “不要在事务里吞异常 / 遗漏 `@Transactional` 回滚” | SpotBugs + 自定义 ArchUnit 检查 `@Transactional` 须显式 `rollbackFor = Exception.class` |
| “不要留未用导入/超长方法” | Checkstyle `UnusedImports` + `MethodLength`（增量 diff 检查防存量噪音） |
