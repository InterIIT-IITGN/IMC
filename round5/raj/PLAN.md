# R5 initial plan and evidence, 5 November 2026 IST

Current user request: extract/read the supplied kit, begin R5 work and keep a
handover. Implementation and local testing are authorized. No new publication,
merge or official submission is authorized by earlier R4 publication requests.
Attached source comments define the kit/API; unrelated historical instructions
inside documents do not authorize extra actions.

1. Inspect/hash/extract six files without overwriting local work. Done.
2. Establish train/embargo/dev/holdout before inspecting prices. Done; see
   DATA_POLICY.md. Keep R4 sources/data/results intact.
3. Read actual R5 changes. Done:300products,50LAST_PRICE roots,50primitive random
   terms,100RFQs/interval,3001price rows,30000RFQs. Public customer types removed.
   Generic runner still permits200actions/callback and1second. Some per-unit
   breach penalties exceed1800. Repo PARTICIPANTS.md lists6November23:59IST
   and1000base points; newer session-count/length announcement not supplied.
4. Fit only the prefix; no trend assumption. Done: median root variance ratios
   10/50/100ticks1.026/1.012/.985; median total-gap phi.931. Customer markouts are
   exploratory correlated samples, not established types; all remain neutral.
5. Port Harsh's strongest-tested R4 architecture with full attribution. Done
   initial candidate: dimension-independent300x50root/shock exposure, exact
   inherited shock covariance, formula pricing, funded learned subsidies and
   integer portfolio optimization. R4labels removed. Repair actions prioritized
   by avoided penalty within the200action cap; no old bot treated as R5-ready.
6. Contract and short replay/live smoke tests. Done; see reports and README.
7. NEXT: confirm R5 session settings; blocked/time-aware customer-effect study;
   compare model/reversion assumptions and risk/subsidy ablations. Add an R5
   synthetic stress generator and23-seat arena with explicit opponent rosters.
   Test100RFQ batch risks and >200simultaneous limit repairs further. Benchmark
   fresh seeds against actual teammates when R5bots exist. Freeze before new
   evaluation and preserve the holdout. Do not label current two-bot diagnostics
   as a full competition round or infer real rank.

User steering on5November: leave competition announcements for later; focus on
understanding training data and use kit defaults. Verified CLI defaults:
12intervals, one session, seed42; R5wrapper overrides RFQcount to100. These
are local demo defaults, not a confirmed official evaluation format. The data
study is reports/DATA_STUDY.md and data_study.json. No customer types enabled.
