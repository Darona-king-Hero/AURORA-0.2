# AURORA 0.2 → 0.3 roadmap

## 0.2 foundation (this package)
- Android browser control panel and authenticated REST API
- Project and job lifecycle
- JAR inspection, report artifacts, recovery package
- Optional CFR adapter
- Resource-only repack build, static validation, research records

## 0.3 engineering targets
1. Isolated worker containers per job; CPU, memory, disk and wall-clock quotas.
2. CFR + Fernflower/Procyon comparison, symbol index, class/method cross-reference.
3. ASM-based bytecode patch system with patch manifests and rollback.
4. Java ME toolchain profiles: CLDC 1.0/1.1, MIDP 1.0/2.0, vendor APIs,
   preverifier selection, classfile/API compatibility checks.
5. Resource editor with image/audio preview and path/case validation.
6. FreeJ2ME/J2ME Loader integration with screenshot capture and scripted test cases.
7. Diff viewer, provenance, reproducible build manifest, regression suite.
8. Optional AI provider adapter; model suggestions must be reviewed before applying.
9. Native Android app only after API stabilizes; retain browser PWA as fallback.

## Release gate
Never mark a game "working" from ZIP integrity alone. A release report must distinguish:
- archive validation
- manifest/MIDlet validation
- class/API/preverification validation
- emulator launch result
- manual device result
- known failures and untested areas
