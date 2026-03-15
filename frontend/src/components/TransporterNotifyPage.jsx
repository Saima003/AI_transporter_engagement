import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import * as XLSX from "xlsx";
import { api } from "../api";

const navItems = [
    "Create Procurements",
    "Add Lanes",
    "Shortlist LSPs",
    "Add Notifications",
    "Publish Schedule",
    "Upload RFQ Documents",
    "Request Documents",
    "LSP Ratecards",
    "Analyze Now",
];

// const toNumber = (value) => {
//     const parsed = Number.parseFloat(value);
//     return Number.isFinite(parsed) ? parsed : 0;
// };

// const formatCompactNumber = (value) => {
//     const numeric = toNumber(value);
//     return numeric ? numeric.toLocaleString("en-IN") : "0";
// };

// const formatCountdown = (remainingMs) => {
//     if (!Number.isFinite(remainingMs) || remainingMs <= 0) {
//         return "Deadline reached";
//     }

//     const totalMinutes = Math.floor(remainingMs / 60000);
//     const days = Math.floor(totalMinutes / (60 * 24));
//     const hours = Math.floor((totalMinutes % (60 * 24)) / 60);
//     const minutes = totalMinutes % 60;

//     return `${days}d ${String(hours).padStart(2, "0")}h ${String(minutes).padStart(2, "0")}m left`;
// };

export default function TransporterNotifyPage() {
    const [transporters, setTransporters] = useState([]);
    const [selectedIds, setSelectedIds] = useState([]);
    const [checkedIds, setCheckedIds] = useState([]);
    const [selectedMap, setSelectedMap] = useState({});
    const [search, setSearch] = useState("");
    const [notifying, setNotifying] = useState(false);
    const [statusText, setStatusText] = useState(
        "Type at least 2 characters to search transporters from DB.",
    );
    const [apiLoading, setApiLoading] = useState(false);
    const [uploadingLsps, setUploadingLsps] = useState(false);
    const [deadlineText, setDeadlineText] = useState("Deadline unavailable");
    const [deadlineAt, setDeadlineAt] = useState(null);
    const [finalReminding, setFinalReminding] = useState(false);
    const debounceTimer = useRef(null);
    const uploadInputRef = useRef(null);

    const getNameColumnKey = (rows) => {
        const headerPriority = [
            "transporter",
            "transporter name",
            "lsp",
            "lsp name",
            "vendor",
            "vendor name",
            "name",
        ];

        const keyScore = new Map();
        rows.slice(0, 10).forEach((row) => {
            Object.keys(row || {}).forEach((rawKey) => {
                const key = String(rawKey || "").trim();
                if (!key) return;
                const normalized = key.toLowerCase();

                let score = 0;
                if (/transporter/.test(normalized)) score += 6;
                if (/lsp/.test(normalized)) score += 5;
                if (/vendor/.test(normalized)) score += 4;
                if (/name/.test(normalized)) score += 2;

                const priorityIndex = headerPriority.findIndex(
                    (token) => normalized === token,
                );
                if (priorityIndex >= 0) {
                    score += 10 - priorityIndex;
                }

                if (score > 0) {
                    keyScore.set(key, Math.max(score, keyScore.get(key) || 0));
                }
            });
        });

        const ranked = [...keyScore.entries()].sort((a, b) => b[1] - a[1]);
        return ranked.length ? ranked[0][0] : null;
    };

    const handleUploadAndFetch = async (event) => {
        const file = event.target.files?.[0];
        if (!file) return;

        setUploadingLsps(true);
        setApiLoading(true);
        setStatusText("Reading file and matching transporter names from DB...");

        try {
            const bytes = await file.arrayBuffer();
            const workbook = XLSX.read(bytes, { type: "array" });
            const firstSheetName = workbook.SheetNames[0];

            if (!firstSheetName) {
                setStatusText("No worksheet found in uploaded file.");
                return;
            }

            const rows = XLSX.utils.sheet_to_json(
                workbook.Sheets[firstSheetName],
                {
                    defval: "",
                },
            );

            if (!rows.length) {
                setStatusText("Uploaded file has no rows to process.");
                return;
            }

            const nameColumnKey = getNameColumnKey(rows);
            if (!nameColumnKey) {
                setStatusText(
                    "No transporter-like column found. Use a column like Transporter, LSP Name, Vendor Name, or Name.",
                );
                return;
            }

            const names = [
                ...new Set(
                    rows
                        .map((row) => String(row[nameColumnKey] || "").trim())
                        .filter((name) => name.length >= 2),
                ),
            ];

            if (!names.length) {
                setStatusText(
                    `No valid transporter names found in column \"${nameColumnKey}\".`,
                );
                return;
            }

            const responses = await Promise.allSettled(
                names.map((name) =>
                    api.get("/admin/transporters", {
                        params: { search: name },
                    }),
                ),
            );

            const merged = [];
            const seen = new Set();
            responses.forEach((result) => {
                if (result.status !== "fulfilled") return;
                (result.value?.data || []).forEach((item) => {
                    const id =
                        item.transporter_id || item.transporterCode || item.id;
                    const idKey = String(id || "").trim();
                    if (!idKey || seen.has(idKey)) return;
                    seen.add(idKey);
                    merged.push(item);
                });
            });

            setTransporters(merged);
            setSearch("");
            setCheckedIds([]);
            setStatusText(
                merged.length
                    ? `Loaded ${merged.length} transporters from ${names.length} uploaded names (column: ${nameColumnKey}).`
                    : `No transporters matched in DB from ${names.length} uploaded names (column: ${nameColumnKey}).`,
            );
        } catch {
            setStatusText(
                "Unable to process the uploaded file. Please upload CSV, XLS, or XLSX.",
            );
        } finally {
            setUploadingLsps(false);
            setApiLoading(false);
            if (event.target) {
                event.target.value = "";
            }
        }
    };

    const fetchTransporters = useCallback(async (query = "") => {
        const trimmed = query.trim();
        if (trimmed.length < 2) {
            setTransporters([]);
            setApiLoading(false);
            return;
        }

        setApiLoading(true);
        try {
            const { data } = await api.get("/admin/transporters", {
                params: { search: trimmed },
            });
            setTransporters(data || []);
        } catch {
            setStatusText("Unable to search transporters right now.");
        } finally {
            setApiLoading(false);
        }
    }, []);

    const handleSearchChange = (value) => {
        setSearch(value);
        setStatusText("");
        if (debounceTimer.current) {
            clearTimeout(debounceTimer.current);
        }
        debounceTimer.current = setTimeout(() => fetchTransporters(value), 400);
    };
    const toNumber = (value) => {
        const parsed = Number.parseFloat(value);
        return Number.isFinite(parsed) ? parsed : 0;
    };

    const formatCompactNumber = (value) => {
        const numeric = toNumber(value);
        return numeric ? numeric.toLocaleString("en-IN") : "0";
    };

    const formatCountdown = (remainingMs) => {
        if (!Number.isFinite(remainingMs) || remainingMs <= 0) {
            return "Deadline reached";
        }

        const totalMinutes = Math.floor(remainingMs / 60000);
        const days = Math.floor(totalMinutes / (60 * 24));
        const hours = Math.floor((totalMinutes % (60 * 24)) / 60);
        const minutes = totalMinutes % 60;

        return `${days}d ${String(hours).padStart(2, "0")}h ${String(minutes).padStart(2, "0")}m left`;
    };
    useEffect(() => {
        const visibleIds = new Set(
            transporters.map(
                (t) => t.transporter_id || t.transporterCode || t.id,
            ),
        );
        setCheckedIds((prev) => prev.filter((id) => visibleIds.has(id)));
    }, [transporters]);

    useEffect(() => {
        const fetchDeadline = async () => {
            try {
                const { data } = await api.get("/admin/ratecard-deadline");
                const deadline = data?.deadline || "";
                const parsedDeadlineAt = data?.deadlineAt
                    ? new Date(data.deadlineAt)
                    : null;

                setDeadlineAt(
                    parsedDeadlineAt &&
                        !Number.isNaN(parsedDeadlineAt.getTime())
                        ? parsedDeadlineAt
                        : null,
                );
                // setDeadlineText(
                //     deadline
                //         ? `Final Reminder (${formatCountdown(parsedDeadlineAt ? parsedDeadlineAt.getTime() - Date.now() : NaN)})`
                //         : "Final Reminder (Deadline unavailable)",
                // );
            } catch {
                setDeadlineAt(null);
                setDeadlineText("Final Reminder (Deadline unavailable)");
            }
        };

        fetchDeadline();
    }, []);

    useEffect(() => {
        if (!deadlineAt) {
            return;
        }

        const timer = setInterval(() => {
            const remaining = deadlineAt.getTime() - Date.now();
            setDeadlineText(`Final Reminder (${formatCountdown(remaining)})`);
        }, 1000);

        return () => clearInterval(timer);
    }, [deadlineAt]);

    const shortlistRows = useMemo(() => {
        const seenIds = new Set();

        const rows = transporters.map((transporter) => {
            const rawId =
                transporter.transporter_id ||
                transporter.transporterCode ||
                transporter.id;
            const transporterId = String(rawId || "").trim();
            const rawName =
                transporter.transporter_name ||
                transporter.transporterName ||
                "";
            const transporterName = String(rawName).trim();
            const profileCompletion =
                Number.parseInt(transporter.percentage_completion || 0, 10) ||
                0;
            const turnover =
                transporter.turnover?.[0]?.amount ||
                transporter.turnoverCr ||
                0;
            const profit =
                transporter.net_profit?.[0]?.amount ||
                transporter.profitCr ||
                0;
            const ownedFleet =
                transporter.owned_fleet?.amount ||
                transporter.ownedFleet ||
                "---";
            const zone =
                Array.isArray(transporter.zone) && transporter.zone.length
                    ? transporter.zone.join(", ")
                    : "All";
            const sectorSource =
                transporter.industry_served || transporter.sector || [];
            const sector =
                Array.isArray(sectorSource) && sectorSource.length
                    ? sectorSource.join(", ")
                    : "General";

            return {
                transporterId,
                transporterName,
                profileCompletion,
                industryRating: transporter.industryRating || 4.6,
                turnover,
                profit,
                ownedFleet,
                zone,
                sector,
            };
        });

        return rows.filter((row) => {
            if (!row.transporterId || !row.transporterName) {
                return false;
            }
            if (seenIds.has(row.transporterId)) {
                return false;
            }
            seenIds.add(row.transporterId);
            return true;
        });
    }, [transporters]);

    const filteredRows = useMemo(() => {
        const query = search.trim().toLowerCase();
        if (!query) {
            return shortlistRows;
        }
        return shortlistRows.filter((row) => {
            return (
                row.transporterName.toLowerCase().includes(query) ||
                row.transporterId.toLowerCase().includes(query)
            );
        });
    }, [search, shortlistRows]);

    const allVisibleChecked =
        filteredRows.length > 0 &&
        filteredRows.every((row) => checkedIds.includes(row.transporterId));

    const toggleSelection = (transporterId) => {
        if (selectedIds.includes(transporterId)) {
            return;
        }

        setCheckedIds((current) => {
            if (current.includes(transporterId)) {
                return current.filter((id) => id !== transporterId);
            }
            return [...current, transporterId];
        });
    };

    const toggleAllVisible = () => {
        const visibleIds = filteredRows
            .map((row) => row.transporterId)
            .filter((id) => !selectedIds.includes(id));

        setCheckedIds((current) => {
            if (allVisibleChecked) {
                return current.filter((id) => !visibleIds.includes(id));
            }

            const next = new Set(current);
            visibleIds.forEach((id) => next.add(id));
            return [...next];
        });
    };

    const handleAddSelected = () => {
        if (!checkedIds.length) {
            return;
        }

        const newEntries = {};
        checkedIds.forEach((id) => {
            const row = shortlistRows.find((r) => r.transporterId === id);
            if (row) newEntries[id] = row.transporterName;
        });

        setSelectedIds((current) => {
            const next = new Set(current);
            checkedIds.forEach((id) => next.add(id));
            return [...next];
        });
        setSelectedMap((current) => ({ ...current, ...newEntries }));
        setCheckedIds([]);
        setStatusText(
            `${checkedIds.length} transporter${checkedIds.length === 1 ? "" : "s"} added. Total selected: ${selectedIds.length + checkedIds.filter((id) => !selectedIds.includes(id)).length}.`,
        );
    };

    const removeSelectedId = (id) => {
        setSelectedIds((current) => current.filter((sid) => sid !== id));
        setSelectedMap((current) => {
            const next = { ...current };
            delete next[id];
            return next;
        });
    };

    const handleSubmit = () => {
        setStatusText(
            `${selectedIds.length} transporter${selectedIds.length === 1 ? "" : "s"} shortlisted.`,
        );
    };

    const handleNotify = async () => {
        if (!selectedIds.length) return;

        setNotifying(true);
        setStatusText("Sending calls to selected transporters...");

        const callResults = await Promise.allSettled(
            selectedIds.map((transporterId) =>
                api.post(`/admin/transporters/${transporterId}/start-call`),
            ),
        );

        const successCount = callResults.filter(
            (result) => result.status === "fulfilled",
        ).length;
        const failureCount = callResults.length - successCount;

        setNotifying(false);
        setStatusText(
            failureCount
                ? `Notified ${successCount} transporter${successCount === 1 ? "" : "s"}; ${failureCount} failed.`
                : `Notified ${successCount} transporter${successCount === 1 ? "" : "s"} successfully.`,
        );
        fetchTransporters(search);
    };

    const handleFinalReminder = async () => {
        if (!selectedIds.length) {
            setStatusText(
                "Select at least one transporter to send final reminder calls.",
            );
            return;
        }

        setFinalReminding(true);
        setStatusText(
            "Sending final reminder calls using last answered POC and selected language...",
        );

        const reminderResults = await Promise.allSettled(
            selectedIds.map((transporterId) =>
                api.post(
                    `/admin/transporters/${transporterId}/start-call`,
                    {},
                    { params: { stage: "last_day_reminder" } },
                ),
            ),
        );

        const successCount = reminderResults.filter(
            (result) =>
                result.status === "fulfilled" && result.value?.data?.sid,
        ).length;
        const skippedOrFailed = reminderResults.length - successCount;

        setFinalReminding(false);
        setStatusText(
            skippedOrFailed
                ? `Final reminder sent for ${successCount} transporter${successCount === 1 ? "" : "s"}; ${skippedOrFailed} skipped/failed (not interested, already submitted, or missing contact).`
                : `Final reminder sent for ${successCount} transporter${successCount === 1 ? "" : "s"}.`,
        );
    };

    return (
        <div className="procurement-shell">
            <aside className="procurement-sidebar">
                <div className="sidebar-brand">LoRRI</div>
                <div className="sidebar-close">x</div>
                <div className="sidebar-group-title">Procurements</div>
                <nav className="sidebar-nav">
                    {navItems.map((item) => (
                        <button
                            key={item}
                            type="button"
                            className={`sidebar-link${item === "Shortlist LSPs" ? " active" : ""}`}
                        >
                            <span className="sidebar-link-dot" />
                            {item}
                        </button>
                    ))}
                </nav>
                <div className="sidebar-group-footer">Auctions</div>
            </aside>

            <main className="procurement-main">
                <header className="procurement-topbar">
                    <div className="topbar-spacer" />
                    <h1>LoRRI Procure</h1>
                    <div className="topbar-user">Smeet</div>
                </header>

                <section className="procurement-content">
                    <div className="procurement-heading-row">
                        <div>
                            <h2>Test 14Aug : Shortlist LSPs</h2>
                            <div className="procurement-badges">
                                <span className="badge badge-outline">
                                    TLN140825004
                                </span>
                                <span className="badge badge-solid">
                                    PROCUREMENT | UPCOMING
                                </span>
                            </div>
                        </div>
                        <div className="procurement-toolbar-icons">
                            <button
                                type="button"
                                className="deadline-reminder-btn header-countdown-btn"
                                onClick={handleFinalReminder}
                                disabled={
                                    finalReminding || selectedIds.length === 0
                                }
                                title="Call selected transporters with final reminder"
                            >
                                {finalReminding
                                    ? "Sending Final Reminder..."
                                    : deadlineText}
                            </button>
                            <button type="button" className="toolbar-icon">
                                o
                            </button>
                            <button type="button" className="toolbar-icon">
                                ?
                            </button>
                        </div>
                    </div>

                    <div className="procurement-toolbar">
                        <input
                            className="toolbar-input toolbar-input-wide"
                            value={search}
                            onChange={(event) =>
                                handleSearchChange(event.target.value)
                            }
                            placeholder="Search transporters in DB..."
                        />
                        <div className="toolbar-pill">
                            {selectedIds.length === 0
                                ? "No items selected"
                                : selectedIds.length === 1
                                  ? "1 item selected"
                                  : `${selectedIds.length} items selected`}
                        </div>
                        <label className="toolbar-select-wrap">
                            <span>Fetch from Vendor Master :</span>
                            <select className="toolbar-select" defaultValue="">
                                <option value="" disabled>
                                    Select...
                                </option>
                                <option value="west">West Region</option>
                                <option value="north">North Region</option>
                            </select>
                        </label>
                        <button
                            type="button"
                            className="small-action add-action"
                            onClick={handleAddSelected}
                            disabled={checkedIds.length === 0}
                        >
                            +
                        </button>
                        <button
                            type="button"
                            className="fetch-action"
                            onClick={() => uploadInputRef.current?.click()}
                            disabled={uploadingLsps}
                        >
                            {uploadingLsps
                                ? "Uploading..."
                                : "Upload and Fetch LSPs"}
                        </button>
                        <input
                            ref={uploadInputRef}
                            type="file"
                            accept=".csv,.xls,.xlsx"
                            onChange={handleUploadAndFetch}
                            style={{ display: "none" }}
                        />
                    </div>

                    <div className="shortlist-card">
                        <div className="shortlist-filters">
                            <div className="filter-cell filter-search">
                                <input
                                    className="table-search"
                                    value={search}
                                    onChange={(event) =>
                                        handleSearchChange(event.target.value)
                                    }
                                    placeholder="Search LSP Name..."
                                />
                                {apiLoading ? (
                                    <span className="search-loading">
                                        searching...
                                    </span>
                                ) : null}
                            </div>
                            <div className="filter-cell slider-filter">
                                <span>Industry Ratings</span>
                                <div className="fake-slider" />
                            </div>
                            <div className="filter-cell slider-filter">
                                <span>Profile Completion</span>
                                <div className="fake-slider" />
                            </div>
                            <div className="filter-cell">Owned Fleet</div>
                            <div className="filter-cell slider-filter">
                                <span>Turnover (Cr)</span>
                                <div className="fake-slider" />
                            </div>
                            <div className="filter-cell slider-filter">
                                <span>Profit (Cr)</span>
                                <div className="fake-slider" />
                            </div>
                            <div className="filter-cell select-filter">
                                <span>Zone</span>
                                <select>
                                    <option>All</option>
                                </select>
                            </div>
                            <div className="filter-cell select-filter">
                                <span>Sector</span>
                                <select>
                                    <option>All</option>
                                </select>
                            </div>
                        </div>

                        <table className="shortlist-table">
                            <thead>
                                <tr>
                                    <th className="checkbox-col">
                                        <input
                                            type="checkbox"
                                            checked={allVisibleChecked}
                                            onChange={toggleAllVisible}
                                        />
                                    </th>
                                    <th>LSP Name</th>
                                    <th>Industry Ratings</th>
                                    <th>Profile Completion</th>
                                    <th>Owned Fleet</th>
                                    <th>Turnover (Cr)</th>
                                    <th>Profit (Cr)</th>
                                    <th>Zone</th>
                                    <th>Sector</th>
                                </tr>
                            </thead>
                            <tbody>
                                {selectedIds.map((id) => {
                                    const full = shortlistRows.find(
                                        (r) => r.transporterId === id,
                                    );
                                    const name = selectedMap[id] || id;
                                    return (
                                        <tr
                                            key={`selected-${id}`}
                                            className="selected-transporter-row"
                                        >
                                            <td className="checkbox-col">
                                                <input
                                                    type="checkbox"
                                                    checked
                                                    disabled
                                                    readOnly
                                                />
                                            </td>
                                            <td>
                                                <div className="transporter-name-cell">
                                                    <span className="transporter-name-pill">
                                                        {name}
                                                    </span>
                                                    <button
                                                        type="button"
                                                        className="remove-selected-btn inline-remove"
                                                        onClick={() =>
                                                            removeSelectedId(id)
                                                        }
                                                        title="Remove"
                                                    >
                                                        ✕
                                                    </button>
                                                </div>
                                            </td>
                                            <td>
                                                {full
                                                    ? full.industryRating.toFixed(
                                                          1,
                                                      )
                                                    : "---"}
                                            </td>
                                            <td>
                                                {full ? (
                                                    <div
                                                        className="completion-ring"
                                                        style={{
                                                            "--completion": `${full.profileCompletion}%`,
                                                        }}
                                                    >
                                                        <span>
                                                            {
                                                                full.profileCompletion
                                                            }
                                                            %
                                                        </span>
                                                    </div>
                                                ) : (
                                                    "---"
                                                )}
                                            </td>
                                            <td>
                                                {full ? full.ownedFleet : "---"}
                                            </td>
                                            <td>
                                                {full
                                                    ? formatCompactNumber(
                                                          full.turnover,
                                                      )
                                                    : "---"}
                                            </td>
                                            <td>
                                                {full
                                                    ? formatCompactNumber(
                                                          full.profit,
                                                      )
                                                    : "---"}
                                            </td>
                                            <td>{full ? full.zone : "---"}</td>
                                            <td>
                                                {full ? full.sector : "---"}
                                            </td>
                                        </tr>
                                    );
                                })}
                                {filteredRows
                                    .filter(
                                        (row) =>
                                            !selectedIds.includes(
                                                row.transporterId,
                                            ),
                                    )
                                    .map((row) => (
                                        <tr key={row.transporterId}>
                                            <td className="checkbox-col">
                                                <input
                                                    type="checkbox"
                                                    checked={checkedIds.includes(
                                                        row.transporterId,
                                                    )}
                                                    disabled={selectedIds.includes(
                                                        row.transporterId,
                                                    )}
                                                    onChange={() =>
                                                        toggleSelection(
                                                            row.transporterId,
                                                        )
                                                    }
                                                />
                                            </td>
                                            <td>
                                                <div className="transporter-name-cell">
                                                    <span className="transporter-name-pill">
                                                        {row.transporterName}
                                                    </span>
                                                    <span className="transporter-subid">
                                                        {row.transporterId}
                                                        {selectedIds.includes(
                                                            row.transporterId,
                                                        )
                                                            ? " • selected"
                                                            : ""}
                                                    </span>
                                                </div>
                                            </td>
                                            <td>
                                                {row.industryRating.toFixed(1)}
                                            </td>
                                            <td>
                                                <div
                                                    className="completion-ring"
                                                    style={{
                                                        "--completion": `${row.profileCompletion}%`,
                                                    }}
                                                >
                                                    <span>
                                                        {row.profileCompletion}%
                                                    </span>
                                                </div>
                                            </td>
                                            <td>{row.ownedFleet}</td>
                                            <td>
                                                {formatCompactNumber(
                                                    row.turnover,
                                                )}
                                            </td>
                                            <td>
                                                {formatCompactNumber(
                                                    row.profit,
                                                )}
                                            </td>
                                            <td>{row.zone}</td>
                                            <td>{row.sector}</td>
                                        </tr>
                                    ))}
                                {!apiLoading &&
                                filteredRows.filter(
                                    (r) =>
                                        !selectedIds.includes(r.transporterId),
                                ).length === 0 &&
                                selectedIds.length === 0 ? (
                                    <tr>
                                        <td colSpan={9}>
                                            No transporters found for this
                                            search.
                                        </td>
                                    </tr>
                                ) : null}
                            </tbody>
                        </table>
                    </div>

                    <div className="procurement-footer-bar">
                        <div className="footer-pagination">
                            Page <strong>1</strong> of <strong>1</strong>
                        </div>
                        <div className="footer-actions">
                            <button
                                type="button"
                                className="download-action"
                                onClick={() => {
                                    window.open(
                                        `${api.defaults.baseURL}/admin/report/excel`,
                                        "_blank",
                                    );
                                }}
                            >
                                &#8595; Download Report
                            </button>
                            <button
                                type="button"
                                className="secondary-action"
                                onClick={handleSubmit}
                                disabled={notifying}
                            >
                                Submit
                            </button>
                            <button
                                type="button"
                                className="primary-action"
                                onClick={handleNotify}
                                disabled={notifying || selectedIds.length === 0}
                            >
                                {notifying
                                    ? "Notifying..."
                                    : "Submit and Notify"}
                            </button>
                        </div>
                    </div>

                    {statusText ? (
                        <div className="notify-status">{statusText}</div>
                    ) : null}
                </section>
            </main>
        </div>
    );
}
