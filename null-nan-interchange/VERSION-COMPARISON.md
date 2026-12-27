# Pre-run version-comparison addendum

Repeat the exact frozen fixture matrix and code with only DuckDB changed from 1.3.2 to 2.0.1, using the existing parent timestamp comparison environment. Keep other dependency versions, native writer/reader calls, row state definitions and thread limits unchanged. Independently reconstruct both aggregate matrices, report all transitions including signed-zero and null/NaN controls, and verify two successive new-version outputs match. Compare as version-specific observations, not an attribution of an undocumented cause or universal ranking.
