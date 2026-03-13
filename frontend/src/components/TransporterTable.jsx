import { api } from "../api";

export default function TransporterTable({ transporters, refresh }) {
    const startCall = async (id) => {
        await api.post(`/admin/transporters/${id}/start-call`);
        refresh();
    };

    const lastDayReminder = async (id) => {
        await api.post(`/admin/transporters/${id}/last-day-reminder`);
        refresh();
    };

    return (
        <div className="card">
            <div className="tableHeader">
                <h2>Transporters</h2>
                <button onClick={refresh}>Refresh</button>
            </div>
            <table>
                <thead>
                    <tr>
                        <th>Name</th>
                        <th>Language</th>
                        <th>Interested</th>
                        <th>Stage</th>
                        <th>Attempts</th>
                        <th>Active POC</th>
                        <th>Actions</th>
                    </tr>
                </thead>
                <tbody>
                    {transporters.map((t) => {
                        const transporterId =
                            t.transporter_id || t.transporterCode || t.id;
                        const poc = t.pocs?.[t.activePocIndex] || {};
                        return (
                            <tr key={transporterId}>
                                <td>{t.transporterName}</td>
                                <td>{t.language || "-"}</td>
                                <td>{t.interested}</td>
                                <td>{t.workflowStage}</td>
                                <td>{t.totalCallAttempts || 0}</td>
                                <td>{poc.name || "-"}</td>
                                <td>
                                    <div className="actions">
                                        <button
                                            onClick={() =>
                                                startCall(transporterId)
                                            }
                                        >
                                            Start Call
                                        </button>
                                        <button
                                            onClick={() =>
                                                lastDayReminder(transporterId)
                                            }
                                        >
                                            Last-Day Reminder
                                        </button>
                                    </div>
                                </td>
                            </tr>
                        );
                    })}
                </tbody>
            </table>
        </div>
    );
}
