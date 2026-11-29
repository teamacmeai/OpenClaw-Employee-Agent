```markdown
# End-of-Day (EOD) Report

## Projects & Code Changes

### billing-service
- **net +219 lines**
  - file `internal/eventBus.go`: +153 / -69 (3 edits)
  - file `app/orderSync.py`: +75 / -36 (1 edit)
  - file `lib/pageLayout.js`: +71 / -45 (1 edit)
  - file `src/styles/metricsExporter.css`: +73 / -3 (1 edit)
  - commit `975729f` on `feat/rateLimiter`: update formState
  - commit `23d5a4f` on `feat/eventBus`: update orderSync
  - open failure: `pytest`
  - open failure: `npm run lint`

### docs-site
- **net +219 lines**
  - file `src/services/paymentRouter.ts`: +8 / -13 (1 edit)
  - file `app/metricsExporter.py`: +93 / -63 (2 edits)
  - file `src/hooks/searchIndex.ts`: +95 / -70 (3 edits)
  - file `src/components/orderSync.tsx`: +232 / -63 (2 edits)
  - commit `70f5890` on `feat/tokenRefresh`: update eventBus
  - fixed failure: `go test ./...`
  - open failure: `go test ./...`

### auth-gateway
- **net +145 lines**
  - file `src/styles/pageLayout.css`: +64 / -72 (2 edits)
  - file `internal/configLoader.go`: +14 / -0 (1 edit)
  - file `lib/eventBus.js`: +125 / -62 (2 edits)
  - file `src/services/metricsExporter.ts`: +10 / -55 (1 edit)
  - file `src/hooks/paymentRouter.ts`: +161 / -40 (2 edits)
  - commit `f9243a8` on `feat/paymentRouter`: update formState
  - commit `06b4092` on `feat/formState`: update searchIndex

### data-pipeline
- **net +250 lines**
  - file `internal/invoiceBuilder.go`: +134 / -88 (3 edits)
  - file `src/styles/formState.css`: +45 / -28 (1 edit)
  - file `app/pageLayout.py`: +134 / -60 (2 edits)
  - file `lib/metricsExporter.js`: +26 / -21 (1 edit)
  - file `src/hooks/configLoader.ts`: +108 / -0 (1 edit)
  - commit `6f5da2c` on `feat/paymentRouter`: update eventBus
  - commit `55404e4` on `feat/metricsExporter`: update metricsExporter
  - fixed failure: `npm run build`

### search-api
- **net +114 lines**
  - file `src/hooks/configLoader.ts`: +70 / -26 (1 edit)
  - file `lib/eventBus.js`: +124 / -91 (2 edits)
  - file `src/styles/invoiceBuilder.css`: +46 / -57 (1 edit)
  - file `src/services/tokenRefresh.ts`: +85 / -37 (1 edit)

## Activity Summary
- **Active Time**: 22902 seconds (6h 21m)
- **Idle Time**: 2675 seconds (0h 44m)
- **Chrome Peak Tabs**: 5
- **Longest Chrome Session**: notion.so "Release checklist" for 550 seconds

## Issues Resolved & Status
- **Billing Service**: 2 commits with hashes `975729f` and `23d5a4f`; 2 test failures fixed; 3 test failures still open
- **Docs Site**: 1 commit with hash `70f5890`; 1 test failure fixed
