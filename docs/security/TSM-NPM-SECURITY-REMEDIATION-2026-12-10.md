# TSM npm dependency security remediation — 2026-12-10

## Scope

This record covers the high- and critical-severity findings reported by the
`tsm-console` npm dependency tree. It does not claim that every moderate
advisory in the wider repository has been resolved or that the full product
release gates have passed.

## Resolved dependency lines

| Lockfile location | Previous version | Remediated version | Reason |
| --- | ---: | ---: | --- |
| `node_modules/cross-spawn` | 7.0.6 | 7.1.2 | Windows batch-file command injection and related escaping fixes |
| `node_modules/dompurify` | 3.4.18 | 3.5.1 | Post-3.4 template-sanitization hardening |
| `node_modules/tar` | 7.5.22 | 8.1.7 | Multiple high-severity archive parsing/extraction fixes |
| `node_modules/ws` | 7.5.13 | 7.5.15 | Patched WebSocket 7.x security releases |
| `node_modules/mqtt/node_modules/ws` | 8.22.2 | 8.23.2 | Patched WebSocket 8.x security releases |

The two WebSocket dependency lines are intentionally pinned to different major
versions. The `mqtt` dependency tree retains its 8.x API line, while the root
development dependency retains its 7.x line. A single global `ws` override
would not preserve that dependency contract.

The `tar@8.1.7` override crosses the previous 7.x dependency range. The
remediation workflow therefore retains a clean locked install, Capacitor CLI
startup check, and asynchronous `tar` create/extract round-trip test as
compatibility gates.

## Verification evidence

GitHub Actions security lockfile refresh run
[48611969348](https://github.com/ATphobia22/Tri-State-Systems-Manager/actions/runs/48611969348)
completed successfully on 2026-12-10. The run:

1. Pinned the repository's declared npm CLI version, 10.9.2.
2. Regenerated the package lock from the explicit security overrides.
3. Verified the five exact package versions listed above.
4. Completed `npm ci --ignore-scripts`.
5. Completed the local Capacitor CLI startup check.
6. Completed the asynchronous tar create/extract content round trip.
7. Completed `npm audit --audit-level=high` and the repository's audit policy validator.
8. Uploaded the lockfile and audit evidence.

The generated audit report recorded zero high and zero critical findings and
four moderate findings. Those moderate findings remain visible and are not
ignored or reclassified by this change.

## Primary advisories

- [cross-spawn GHSA-ghv9-86vm-4v8m](https://github.com/advisories/GHSA-ghv9-86vm-4v8m)
- [ws GHSA-rx28-c24h-x234](https://github.com/websockets/ws/security/advisories/GHSA-rx28-c24h-x234)
- [ws GHSA-w7p6-25gg-jppr](https://github.com/websockets/ws/security/advisories/GHSA-w7p6-25gg-jppr)
- [node-tar GHSA-6wwr-g865-f46r](https://github.com/advisories/ghsa-6wwr-g865-f46r)
- [DOMPurify GHSA-hrxw-jjj6-2g2j](https://github.com/cure53/DOMPurify/security/advisories/GHSA-hrxw-jjj6-2g2j)

## Merge requirements

The pull request remains subject to the full repository CI, geospatial hardening,
Windows/offline runtime, production build, headed E2E, CodeQL, and lockfile
verification checks. A successful dependency refresh is not a production
release certification.
