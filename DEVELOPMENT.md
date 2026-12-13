# Development review · 2026-12-13 UTC

## Design and verification

[MediaConch](https://github.com/MediaArea/MediaConch) separates implementation checks from configurable preservation policies. SIGO similarly distinguishes a processing failure from a delivery mismatch. It does not implement Matroska or FFV1 specification checks.
[ffmpeg-normalize](https://github.com/slhck/ffmpeg-normalize) supports EBU R128 normalization and target levels. SIGO uses explicit loudness bounds and a true-peak ceiling so operators can evaluate an export without modifying it.

The review covered the Python module, tests, packaging, manual workflow, ignore rules, license and project documentation. A synthetic M4A with embedded JPEG passed the earlier video check. The probe now reads attached_pic and decoding uses FFmpeg's uppercase V mapping. Malformed stream lists produce a processing error. Combining decoding and ebur128 removes one FFmpeg invocation for audio-bearing files and verbose frame logs are suppressed. For a five-second 160×90 testsrc2 export at 30000/1001 with a 48 kHz AAC sine, both versions measured −21.8 LUFS and −16.1 dBTP. This is a regression observation, not a throughput benchmark.

Run the suite per CONTRIBUTING.md. The local environment used Linux, Python 3.12.14 and FFmpeg 7.1.5. The manual hosted workflow remains opt-in. No other OS was tested here.

## OpenSSF Criticality Score snapshot

**0.114670** for the public default branch at [96ba549](https://github.com/siddhantt07in/sigo/commit/96ba549c51affb4d50d127ef68af7374c5a65735), before local development. This independent calculation follows the OpenSSF [default config](https://github.com/ossf/criticality_score/blob/0e76c6a99d865dddcbd89dff4117f0a54b1abfb8/internal/scorer/default_config.yml), [collector](https://github.com/ossf/criticality_score/blob/0e76c6a99d865dddcbd89dff4117f0a54b1abfb8/internal/collector/github/source.go) and [normalization](https://github.com/ossf/criticality_score/blob/0e76c6a99d865dddcbd89dff4117f0a54b1abfb8/internal/scorer/algorithm/input.go). It is not an OpenSSF publication or a measure of code quality. Live API results can change or lag.

| Input | Observed | Weight | Upper bound | Evidence |
|---|---:|---:|---:|---|
| Months since creation | 0 | 1 | 120 | [Repository](https://api.github.com/repos/siddhantt07in/sigo) created Dec 13, first commit same day |
| Months since update | 0 | 1 | 120 | Last commit Dec 13, inverted before normalization |
| Contributors | 1 | 2 | 5000 | [Including anonymous](https://api.github.com/repos/siddhantt07in/sigo/contributors?anon=1) |
| Organizations | 0 | 1 | 10 | Sole contributor's [public company field](https://api.github.com/users/siddhantt07in) was null |
| Weekly commit frequency | 0.33 | 1 | 1000 | 17 commits divided by 52, rounded to two decimals |
| Releases in last year | 0 | 0.5 | 26 | [Releases](https://api.github.com/repos/siddhantt07in/sigo/releases) empty, project under one day old |
| Updated issues in 90 days | 0 | 0.5 | 5000 | [All states](https://api.github.com/repos/siddhantt07in/sigo/issues?state=all) empty |
| Closed issues in 90 days | 0 | 0.5 | 5000 | Same issue query |
| Comments per issue | 0 | 1 | 15 | Collector uses zero for no updated issues |
| GitHub mentions | 0 | 2 | 500000 | [Quoted commit search](https://api.github.com/search/commits?q=%22siddhantt07in%2Fsigo%22&per_page=1) complete, zero matches |

The contributor API attributed 10 contributions at collection time. The default branch contained 17 commits by one author, confirmed independently by [weekly activity](https://api.github.com/repos/siddhantt07in/sigo/stats/commit_activity) and Git history. Commit mentions are a proxy and cannot establish dependency counts or adoption.

Reproduce with the frozen inputs. The weighted mean includes all ten weights. Only recency, contributors and commit frequency contribute nonzero terms.

```sh
git rev-list --count 96ba549
python -c 'from math import log1p as L; print((1 + 2*L(1)/L(5000) + L(0.33)/L(1000))/10.5)'
```

## Upstream opportunities

- MediaConch [#241](https://github.com/MediaArea/MediaConch/issues/241) and [#229](https://github.com/MediaArea/MediaConch/issues/229) overlap. Offer a compatibility test matrix for optional policy exit codes covering pass, mismatch, runtime errors and mixed batches. Consult the existing threads before choosing semantics.
- MediaConch [#234](https://github.com/MediaArea/MediaConch/issues/234) reports that whole-file parsing resolved the example. Check current CLI help first, then offer a documentation example distinguishing `--ParseSpeed=1` from full report output if still missing.

These were open at review time. No external submissions were made. Follow [MediaArea's contribution guide](https://github.com/MediaArea/MediaConch/blob/master/CONTRIBUTING.md) for any future work. Check for existing work, fork, use a descriptive branch, separate focused commits, sync, review and submit a pull request for maintainer approval.
