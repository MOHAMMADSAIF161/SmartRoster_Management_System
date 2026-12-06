
import React, { useEffect, useMemo, useState } from "react";
import {
  CalendarDays,
  Users,
  Building2,
  Layers3,
  UserRound,
  RefreshCw,
  AlertCircle,
  CheckCircle2,
  ClipboardList,
  History,
} from "lucide-react";

const API =
  import.meta.env.VITE_API_BASE_URL ||  "https://smartroster-management-system.onrender.com";

const months = [
  "January", "February", "March", "April",
  "May", "June", "July", "August",
  "September", "October", "November", "December",
];

const views = [
  { id: "company", label: "Company-wide", icon: Building2 },
  { id: "pod", label: "Pod-wise", icon: Users },
  { id: "brand", label: "Brand-wise", icon: Building2 },
  { id: "process", label: "Process-wise", icon: Layers3 },
  { id: "employee", label: "Employee-wise", icon: UserRound },
];

function groupBy(items, getKey) {
  return items.reduce((result, item) => {
    const key = getKey(item) || "Not available";
    (result[key] ||= []).push(item);
    return result;
  }, {});
}

function parseAuditDisplayValue(value) {
  if (value == null || value === "") return null;
  if (typeof value !== "string") return value;
  const trimmed = value.trim();
  if (!trimmed) return null;
  try { return JSON.parse(trimmed); } catch { return value; }
}

function humanizeAuditKey(key) {
  return String(key)
    .replace(/([a-z0-9])([A-Z])/g, "$1 $2")
    .replace(/_/g, " ")
    .replace(/\b\w/g, (letter) => letter.toUpperCase());
}

function AuditValue({ value }) {
  const parsed = parseAuditDisplayValue(value);
  if (parsed == null) return <span className="audit-empty">—</span>;
  if (Array.isArray(parsed)) {
    if (!parsed.length) return <span className="audit-empty">No details</span>;
    return <div className="audit-value-list">{parsed.map((item, index) => (
      <div className="audit-value-card" key={item?.allocation_id || index}>
        <b className="audit-value-heading">Assignment {index + 1}</b>
        {item && typeof item === "object" ? Object.entries(item).map(([key, val]) => (
          <div className="audit-value-line" key={key}><span>{humanizeAuditKey(key)}</span><strong>{val == null || val === "" ? "—" : typeof val === "object" ? JSON.stringify(val) : String(val)}</strong></div>
        )) : <strong>{String(item)}</strong>}
      </div>
    ))}</div>;
  }
  if (typeof parsed === "object") {
    const entries = Object.entries(parsed);
    if (!entries.length) return <span className="audit-empty">No details</span>;
    return <div className="audit-value-card">{entries.map(([key, val]) => (
      <div className="audit-value-line" key={key}><span>{humanizeAuditKey(key)}</span><strong>{val == null || val === "" ? "—" : typeof val === "object" ? JSON.stringify(val) : String(val)}</strong></div>
    ))}</div>;
  }
  return <span>{String(parsed)}</span>;
}

function getShiftTime(a) {
  if (!a.start_time && !a.end_time) return "Time not available";
  return `${a.start_time || "--"} - ${a.end_time || "--"}`;
}

function AssignmentTable({ assignments, employees = [], onManualEdit }) {
  const [selectedEmployees, setSelectedEmployees] = useState({});
  return (
    <div className="tablewrap">
      <table>
        <thead>
          <tr>
            <th>Date</th>
            <th>Employee</th>
            <th>Brand</th>
            <th>Process</th>
            <th>Shift</th>
            <th>Timing</th>
            {onManualEdit && <th>Manual edit</th>}
          </tr>
        </thead>
        <tbody>
          {assignments.map((a, i) => (
            <tr key={`${a.employee_id}-${a.date}-${a.shift_id}-${i}`}>
              <td>{String(a.date).slice(0, 10)}</td>
              <td>
                <b>{a.employee_name || a.employee_id}</b>
                <br />
                <small>{a.employee_id}</small>
              </td>
              <td>{a.brand_name || a.brand_process_id}</td>
              <td>{a.process_name || a.brand_process_id}</td>
              <td>{a.shift_name || a.shift_id}</td>
              <td>{getShiftTime(a)}</td>
              {onManualEdit && <td>
                <div style={{ display: "flex", gap: 6, minWidth: 230 }}>
                  <select
                    aria-label={`Replacement employee for ${a.allocation_id}`}
                    value={selectedEmployees[a.allocation_id] || ""}
                    onChange={(e) => setSelectedEmployees((old) => ({ ...old, [a.allocation_id]: e.target.value }))}
                    style={{ maxWidth: 170 }}
                  >
                    <option value="">Select employee</option>
                    {employees.filter((employee) => employee.employee_id !== a.employee_id && employee.is_active !== false).map((employee) => (
                      <option key={employee.employee_id} value={employee.employee_id}>{employee.employee_name} ({employee.employee_id})</option>
                    ))}
                  </select>
                  <button type="button" disabled={!selectedEmployees[a.allocation_id]} onClick={() => onManualEdit(a, selectedEmployees[a.allocation_id])}>Save</button>
                </div>
              </td>}
            </tr>
          ))}
          {assignments.length === 0 && (
            <tr>
              <td colSpan={onManualEdit ? 7 : 6}>No assignments available.</td>
            </tr>
          )}
        </tbody>
      </table>
    </div>
  );
}

function DrilldownView({ title, groups, kind = "group", pods = [], assignments = [], employees = [], onManualEdit }) {
  const [selected, setSelected] = useState(null);
  const entries = kind === "pod"
    ? pods.map((pod, index) => ({
        key: pod.pod_id,
        name: pod.pod_name || `Pod ${index + 1}`,
        items: assignments.filter((a) => a.pod_id === pod.pod_id),
        pod,
      }))
    : Object.entries(groups || {}).map(([name, items]) => ({
        key: name,
        name,
        items,
      }));

  const selectedEntry = entries.find((entry) => entry.key === selected);

  return (
    <section className="panel drilldown-panel">
      <div className="panelhead">
        <div>
          <h2>{selectedEntry ? selectedEntry.name : title}</h2>
          <p>{selectedEntry
            ? `${selectedEntry.items.length} assignments`
            : `Select a ${kind === "pod" ? "pod" : kind} to view its roster details`}</p>
        </div>
        {selectedEntry && (
          <button type="button" className="back-button" onClick={() => setSelected(null)}>
            ← Back to all {kind === "pod" ? "pods" : `${kind}s`}
          </button>
        )}
      </div>

      {!selectedEntry ? (
        <div className="drilldown-list">
          {entries.map((entry) => (
            <button
              type="button"
              className="drilldown-card"
              key={entry.key}
              onClick={() => setSelected(entry.key)}
            >
              <span className="drilldown-card-title">{entry.name}</span>
              <span className="drilldown-card-count">
                {kind === "pod" ? `${entry.pod?.employees?.length || 0} employees · ` : ""}
                {entry.items.length} assignments
              </span>
              <span className="drilldown-arrow">View details →</span>
            </button>
          ))}
          {entries.length === 0 && <p>No {kind} records available.</p>}
        </div>
      ) : (
        <>
          {kind === "pod" && (
            <div className="pod-detail-summary">
              <div><small>Pod lead</small><b>{selectedEntry.pod?.pod_lead_name || "Not assigned"}</b></div>
              <div><small>Employees</small><b>{selectedEntry.pod?.employees?.length || 0}</b></div>
            </div>
          )}
          {kind === "pod" && selectedEntry.pod?.employees?.length > 0 && (
            <div className="pod-employee-list">
              <h3>Pod employees</h3>
              {selectedEntry.pod.employees.map((employee) => (
                <div className="pod-employee-row" key={employee.employee_id}>
                  <span>{employee.employee_name}</span>
                  <small>{employee.employee_id}</small>
                </div>
              ))}
            </div>
          )}
          <AssignmentTable assignments={selectedEntry.items} employees={employees} onManualEdit={onManualEdit} />
        </>
      )}
    </section>
  );
}

const masterSections = [
  { id: "employees", label: "Employees" },
  { id: "pods", label: "Pods" },
  { id: "brands", label: "Brands" },
  { id: "processes", label: "Processes" },
  { id: "brand-processes", label: "Brand–Process" },
  { id: "employee-eligibility", label: "Employee Eligibility" },
  { id: "working-rules", label: "Working Rules" },
  { id: "coverage-rules", label: "Coverage Management" },
  { id: "employee-scheduling", label: "Availability, Leave & Offs" },
];

function MasterDataPage() {
  const [section, setSection] = useState("employees");
  const [records, setRecords] = useState({});
  const [lookups, setLookups] = useState({ employees: [], pods: [], brands: [], processes: [], "brand-processes": [] });
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [form, setForm] = useState({});
  const [workingRuleDrafts, setWorkingRuleDrafts] = useState({});
  const [coverageForm, setCoverageForm] = useState({ brand_process_id: "", shift_id: "", day_of_week: "Monday", min_employees: 1, required_employees: 1 });
  const [editingCoverageId, setEditingCoverageId] = useState(null);
  const [phase3Tab, setPhase3Tab] = useState("availability");
  const [availabilityForm, setAvailabilityForm] = useState({ employee_id: "", available_date: "", shift_id: "", is_available: true, reason: "" });
  const [leaveForm, setLeaveForm] = useState({ employee_id: "", start_date: "", end_date: "", leave_type: "Casual" });
  const [weeklyOffForm, setWeeklyOffForm] = useState({ employee_ids: [], day_of_week: "Saturday" });
  const [compOffForm, setCompOffForm] = useState({ employee_id: "", comp_off_date: "", reason: "" });

  const endpoint = (key) => `/master-data/${key}`;
  const getRows = async (key) => {
    const response = await fetch(`${API}${endpoint(key)}`);
    const body = await response.json();
    if (!response.ok) throw new Error(body.detail || `Could not load ${key}`);
    return Array.isArray(body) ? body : body.items || [];
  };

  async function loadAll() {
    setLoading(true); setError("");
    try {
      const keys = [...masterSections.map((item) => item.id).filter((key) => key !== "employee-scheduling"), "availability", "leaves", "weekly-offs", "comp-offs", "shifts"];
      const results = await Promise.all(keys.map(async (key) => [key, await getRows(key)]));
      const next = Object.fromEntries(results);
      setRecords(next);
      setWorkingRuleDrafts(Object.fromEntries(
        (next["working-rules"] || []).map((row) => [row.brand_process_id, {
          operates_monday: row.operates_monday,
          operates_tuesday: row.operates_tuesday,
          operates_wednesday: row.operates_wednesday,
          operates_thursday: row.operates_thursday,
          operates_friday: row.operates_friday,
          operates_saturday: row.operates_saturday,
          operates_sunday: row.operates_sunday,
          public_holiday_policy: row.public_holiday_policy || "CLOSED",
          description: row.description || "",
        }])
      ));
      setLookups({
        employees: next.employees || [], pods: next.pods || [], brands: next.brands || [],
        processes: next.processes || [], "brand-processes": next["brand-processes"] || [],
      });
    } catch (e) { setError(e.message); }
    finally { setLoading(false); }
  }

  useEffect(() => { loadAll(); }, []);

  const fields = {
    pods: [
      { name: "pod_name", label: "Pod name", required: true },
      { name: "pod_lead", label: "Pod lead", type: "select", options: lookups.employees.map(x => [x.employee_id, `${x.employee_name} (${x.employee_id})`]), optional: true },
      { name: "description", label: "Description" },
    ],
    employees: [
      { name: "employee_name", label: "Employee name", required: true },
      { name: "email", label: "Email", type: "email", required: true },
      { name: "phone", label: "Phone" },
      { name: "pod_id", label: "Pod", type: "select", options: lookups.pods.filter(x => x.is_active).map(x => [x.pod_id, x.pod_name]), required: true },
      { name: "joining_date", label: "Joining date", type: "date", required: true },
      { name: "employment_type", label: "Employment type", required: true, placeholder: "Full-time" },
      { name: "max_shifts_per_week", label: "Maximum shifts per week", type: "number", required: true, defaultValue: 5 },
      { name: "max_shifts_per_month", label: "Maximum shifts per month", type: "number", required: true, defaultValue: 22 },
    ],
    brands: [
      { name: "brand_name", label: "Brand name", required: true },
      { name: "brand_category", label: "Brand category", required: true },
      { name: "description", label: "Description" },
    ],
    processes: [
      { name: "process_name", label: "Process name", required: true },
      { name: "process_code", label: "Process code", required: true },
      { name: "description", label: "Description" },
    ],
    "brand-processes": [
      { name: "brand_id", label: "Brand", type: "select", options: lookups.brands.filter(x => x.is_active).map(x => [x.brand_id, x.brand_name]), required: true },
      { name: "process_id", label: "Process", type: "select", options: lookups.processes.filter(x => x.is_active).map(x => [x.process_id, x.process_name]), required: true },
    ],
    "employee-eligibility": [
      { name: "employee_id", label: "Employee", type: "select", options: lookups.employees.filter(x => x.is_active).map(x => [x.employee_id, `${x.employee_name} (${x.employee_id})`]), required: true },
      { name: "brand_process_id", label: "Brand–Process", type: "select", options: lookups["brand-processes"].filter(x => x.is_active).map(x => [x.brand_process_id, `${x.brand_name} / ${x.process_name}`]), required: true },
      { name: "skill_level", label: "Skill level", type: "select", options: ["Beginner", "Intermediate", "Advanced", "Expert"].map(x => [x, x]), required: true },
    ],
  };

  const idField = {
    employees: "employee_id", pods: "pod_id", brands: "brand_id", processes: "process_id",
    "brand-processes": "brand_process_id", "employee-eligibility": "eligibility_id",
  };
  const titleField = {
    employees: "employee_name", pods: "pod_name", brands: "brand_name", processes: "process_name",
    "brand-processes": "brand_process_id", "employee-eligibility": "eligibility_id",
  };
  const deactivatePath = {
    employees: "employees", pods: "pods", brands: "brands", processes: "processes",
    "brand-processes": "brand-processes", "employee-eligibility": "employee-eligibility",
  };

  function updateWorkingRule(brandProcessId, field, value) {
    setWorkingRuleDrafts((previous) => ({
      ...previous,
      [brandProcessId]: { ...previous[brandProcessId], [field]: value },
    }));
  }

  async function saveWorkingRule(brandProcessId) {
    setSaving(true); setError(""); setMessage("");
    try {
      const response = await fetch(`${API}/master-data/working-rules/${brandProcessId}`, {
        method: "PUT",
        headers: { "Content-Type": "application/json", Accept: "application/json" },
        body: JSON.stringify(workingRuleDrafts[brandProcessId]),
      });
      const body = await response.json();
      if (!response.ok) throw new Error(body.detail || "Could not save working rules.");
      setMessage(body.message || "Working rules saved.");
      await loadAll();
    } catch (e) {
      setError(e.message);
    } finally {
      setSaving(false);
    }
  }

  async function saveCoverageRule(event) {
    event.preventDefault(); setSaving(true); setError(""); setMessage("");
    try {
      const payload = { ...coverageForm, min_employees: Number(coverageForm.min_employees), required_employees: Number(coverageForm.required_employees) };
      const url = editingCoverageId ? `${API}/master-data/coverage-rules/${editingCoverageId}` : `${API}/master-data/coverage-rules`;
      const response = await fetch(url, { method: editingCoverageId ? "PUT" : "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
      const body = await response.json();
      if (!response.ok) throw new Error(body.detail || "Could not save coverage rule.");
      setMessage(body.message || "Coverage rule saved."); setCoverageForm({ brand_process_id: "", shift_id: "", day_of_week: "Monday", min_employees: 1, required_employees: 1 }); setEditingCoverageId(null); await loadAll();
    } catch (e) { setError(e.message); } finally { setSaving(false); }
  }
  function startEditCoverage(row) { setEditingCoverageId(row.coverage_id); setCoverageForm({ brand_process_id: row.brand_process_id, shift_id: row.shift_id, day_of_week: row.day_of_week, min_employees: row.min_employees, required_employees: row.required_employees }); }
  async function removeCoverageRule(row) {
    if (!window.confirm(`Delete coverage rule ${row.coverage_id}?`)) return;
    setError(""); setMessage("");
    try { const response = await fetch(`${API}/master-data/coverage-rules/${row.coverage_id}`, { method: "DELETE" }); const body = await response.json(); if (!response.ok) throw new Error(body.detail || "Could not delete coverage rule."); setMessage(body.message || "Coverage rule deleted."); await loadAll(); }
    catch (e) { setError(e.message); }
  }

  async function submitPhase3(event, type) {
    event.preventDefault(); setSaving(true); setError(""); setMessage("");
    const forms = { availability: availabilityForm, leaves: leaveForm, "comp-offs": compOffForm };
    try {
      if (type === "weekly-offs") {
        if (!weeklyOffForm.employee_ids.length) throw new Error("Select at least one employee.");
        const existing = records["weekly-offs"] || [];
        const selected = weeklyOffForm.employee_ids;
        let created = 0;
        let skipped = 0;
        for (const employee_id of selected) {
          const alreadyConfigured = existing.some((row) => row.employee_id === employee_id && row.day_of_week === weeklyOffForm.day_of_week && row.is_active);
          if (alreadyConfigured) { skipped += 1; continue; }
          const response = await fetch(`${API}/master-data/weekly-offs`, {
            method: "POST", headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ employee_id, day_of_week: weeklyOffForm.day_of_week }),
          });
          const body = await response.json();
          if (!response.ok) throw new Error(body.detail || `Could not configure weekly off for ${employee_id}.`);
          created += 1;
        }
        setMessage(`${weeklyOffForm.day_of_week} weekly off saved for ${created} employee(s). ${skipped} already had this day configured.`);
        setWeeklyOffForm({ employee_ids: [], day_of_week: "Saturday" });
        await loadAll();
        return;
      }
      const response = await fetch(`${API}/master-data/${type}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(forms[type]) });
      const body = await response.json();
      if (!response.ok) throw new Error(body.detail || `Could not save ${type}.`);
      setMessage(body.message || "Saved successfully.");
      if (type === "availability") setAvailabilityForm({ employee_id: "", available_date: "", shift_id: "", is_available: true, reason: "" });
      if (type === "leaves") setLeaveForm({ employee_id: "", start_date: "", end_date: "", leave_type: "Casual" });
      if (type === "comp-offs") setCompOffForm({ employee_id: "", comp_off_date: "", reason: "" });
      await loadAll();
    } catch (e) { setError(e.message); } finally { setSaving(false); }
  }

  async function updatePhase3Status(type, id, status) {
    setError(""); setMessage("");
    try {
      const response = await fetch(`${API}/master-data/${type}/${id}/status?status=${status}`, { method: "PATCH" });
      const body = await response.json();
      if (!response.ok) throw new Error(body.detail || `Could not update ${type} status.`);
      setMessage(body.message || "Status updated."); await loadAll();
    } catch (e) { setError(e.message); }
  }

  async function removePhase3Record(type, id, action = "DELETE") {
    if (!window.confirm("Are you sure you want to remove this record?")) return;
    setError(""); setMessage("");
    try {
      const response = await fetch(`${API}/master-data/${type}/${id}${action === "PATCH" ? "/deactivate" : ""}`, { method: action });
      const body = await response.json();
      if (!response.ok) throw new Error(body.detail || "Could not remove record.");
      setMessage(body.message || "Record updated."); await loadAll();
    } catch (e) { setError(e.message); }
  }

  async function submitForm(event) {
    event.preventDefault(); setSaving(true); setError(""); setMessage("");
    try {
      const payload = { ...form };
      fields[section].forEach(f => {
        if (f.type === "number" && payload[f.name] !== "") payload[f.name] = Number(payload[f.name]);
        if (payload[f.name] === "") delete payload[f.name];
      });
      const response = await fetch(`${API}${endpoint(section)}`, {
        method: "POST", headers: { "Content-Type": "application/json", Accept: "application/json" },
        body: JSON.stringify(payload),
      });
      const body = await response.json();
      if (!response.ok) throw new Error(typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail));
      setMessage(body.message || "Record created successfully."); setForm({}); await loadAll();
    } catch (e) { setError(e.message); }
    finally { setSaving(false); }
  }

  async function editRecord(row) {
    const key = idField[section];
    const editable = fields[section].filter(f => f.name !== "pod_lead" || section === "pods");
    const changes = {};
    for (const f of editable) {
      const current = row[f.name] ?? "";
      const value = window.prompt(`Update ${f.label}:`, String(current));
      if (value === null) return;
      if (value !== String(current)) changes[f.name] = f.type === "number" ? Number(value) : value;
    }
    if (!Object.keys(changes).length) return;
    setError(""); setMessage("");
    try {
      const response = await fetch(`${API}${endpoint(section)}/${row[key]}`, {
        method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(changes),
      });
      const body = await response.json();
      if (!response.ok) throw new Error(body.detail || "Update failed.");
      setMessage(body.message || "Record updated."); await loadAll();
    } catch (e) { setError(e.message); }
  }

  async function deactivateRecord(row) {
    const key = idField[section];
    if (!window.confirm(`Deactivate ${row[titleField[section]] || row[key]}?`)) return;
    setError(""); setMessage("");
    try {
      const response = await fetch(`${API}${endpoint(deactivatePath[section])}/${row[key]}/deactivate`, { method: "PATCH" });
      const body = await response.json();
      if (!response.ok) throw new Error(body.detail || "Deactivation failed.");
      setMessage(body.message || "Record deactivated."); await loadAll();
    } catch (e) { setError(e.message); }
  }

  const rows = records[section] || [];
  const activeCount = rows.filter(row => row.is_active !== false).length;
  const inputStyle = { width: "100%", padding: "10px 12px", border: "1px solid #d7dce5", borderRadius: 8, background: "white", color: "#182230" };
  const buttonStyle = { border: "1px solid #d7dce5", borderRadius: 8, padding: "9px 13px", background: "white", cursor: "pointer" };

  return <section className="panel" style={{ marginTop: 18 }}>
    <div className="panelhead"><div><h2>Master Data Management</h2><p>Manage employees and the company structure stored in the central database.</p></div><button style={buttonStyle} onClick={loadAll} disabled={loading}><RefreshCw size={15}/> Refresh</button></div>
    <div className="view-tabs" style={{ display: "flex", flexWrap: "wrap", gap: 8, margin: "14px 0" }}>
      {masterSections.map(item => <button key={item.id} className={section === item.id ? "active" : ""} onClick={() => { setSection(item.id); setForm({}); setError(""); setMessage(""); }}>{item.label}</button>)}
    </div>
    {error && <div className="error"><AlertCircle size={17}/>{error}</div>}
    {message && <p className="saved"><CheckCircle2 size={16}/>{message}</p>}
    {section === "employee-scheduling" ? (
      <div style={{ display: "grid", gap: 16, marginTop: 16 }}>
        <div className="view-tabs" style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
          {[ ["availability", "Employee Availability"], ["leaves", "Leave Management"], ["weekly-offs", "Weekly Offs"], ["comp-offs", "Comp-Offs"] ].map(([id, label]) => <button key={id} className={phase3Tab === id ? "active" : ""} onClick={() => setPhase3Tab(id)}>{label}</button>)}
        </div>
        {phase3Tab === "availability" && <>
          <form onSubmit={(e) => submitPhase3(e, "availability")} style={{ border: "1px solid #e1e5ec", borderRadius: 12, padding: 16, display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(180px,1fr))", gap: 12 }}>
            <h3 style={{ gridColumn: "1/-1", margin: 0 }}>Set Employee Availability</h3>
            <label>Employee<select required style={inputStyle} value={availabilityForm.employee_id} onChange={e => setAvailabilityForm(v => ({...v, employee_id:e.target.value}))}><option value="">Select employee</option>{(records.employees||[]).map(e=><option key={e.employee_id} value={e.employee_id}>{e.employee_name} ({e.employee_id})</option>)}</select></label>
            <label>Date<input required type="date" style={inputStyle} value={availabilityForm.available_date} onChange={e=>setAvailabilityForm(v=>({...v,available_date:e.target.value}))}/></label>
            <label>Shift<select required style={inputStyle} value={availabilityForm.shift_id} onChange={e=>setAvailabilityForm(v=>({...v,shift_id:e.target.value}))}><option value="">Select shift</option>{(records.shifts||[]).map(x=><option key={x.shift_id} value={x.shift_id}>{x.shift_name}</option>)}</select></label>
            <label>Availability<select style={inputStyle} value={String(availabilityForm.is_available)} onChange={e=>setAvailabilityForm(v=>({...v,is_available:e.target.value==="true"}))}><option value="true">Available</option><option value="false">Unavailable</option></select></label>
            <label>Reason<input style={inputStyle} maxLength={255} value={availabilityForm.reason} onChange={e=>setAvailabilityForm(v=>({...v,reason:e.target.value}))}/></label>
            <button disabled={saving} type="submit">{saving?"Saving...":"Save Availability"}</button>
          </form>
          <div className="tablewrap"><table><thead><tr><th>Employee</th><th>Date</th><th>Shift</th><th>Status</th><th>Reason</th><th>Action</th></tr></thead><tbody>{(records.availability||[]).map(x=><tr key={x.availability_id}><td>{x.employee_name}</td><td>{String(x.available_date).slice(0,10)}</td><td>{x.shift_name}</td><td>{x.is_available?"Available":"Unavailable"}</td><td>{x.reason||"—"}</td><td><button type="button" onClick={()=>removePhase3Record("availability",x.availability_id)}>Delete</button></td></tr>)}{!(records.availability||[]).length&&<tr><td colSpan="6">No availability records.</td></tr>}</tbody></table></div>
        </>}
        {phase3Tab === "leaves" && <>
          <form onSubmit={(e) => submitPhase3(e, "leaves")} style={{ border: "1px solid #e1e5ec", borderRadius: 12, padding: 16, display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(180px,1fr))", gap: 12 }}>
            <h3 style={{ gridColumn: "1/-1", margin: 0 }}>Create Leave Request</h3>
            <label>Employee<select required style={inputStyle} value={leaveForm.employee_id} onChange={e=>setLeaveForm(v=>({...v,employee_id:e.target.value}))}><option value="">Select employee</option>{(records.employees||[]).map(e=><option key={e.employee_id} value={e.employee_id}>{e.employee_name} ({e.employee_id})</option>)}</select></label>
            <label>Start date<input required type="date" style={inputStyle} value={leaveForm.start_date} onChange={e=>setLeaveForm(v=>({...v,start_date:e.target.value}))}/></label>
            <label>End date<input required type="date" min={leaveForm.start_date||undefined} style={inputStyle} value={leaveForm.end_date} onChange={e=>setLeaveForm(v=>({...v,end_date:e.target.value}))}/></label>
            <label>Leave type<select style={inputStyle} value={leaveForm.leave_type} onChange={e=>setLeaveForm(v=>({...v,leave_type:e.target.value}))}>{["Casual","Sick","Earned","Unpaid","Emergency","Other"].map(x=><option key={x}>{x}</option>)}</select></label>
            <button disabled={saving} type="submit">{saving?"Saving...":"Create Leave"}</button>
          </form>
          <div className="tablewrap"><table><thead><tr><th>Employee</th><th>Dates</th><th>Type</th><th>Status</th><th>Manager action</th></tr></thead><tbody>{(records.leaves||[]).map(x=><tr key={x.leave_id}><td>{x.employee_name}</td><td>{String(x.start_date).slice(0,10)} – {String(x.end_date).slice(0,10)}</td><td>{x.leave_type}</td><td>{x.status}</td><td>{x.status==="Pending"?<><button type="button" onClick={()=>updatePhase3Status("leaves",x.leave_id,"Approved")}>Approve</button> <button type="button" onClick={()=>updatePhase3Status("leaves",x.leave_id,"Rejected")}>Reject</button></>:"—"}</td></tr>)}{!(records.leaves||[]).length&&<tr><td colSpan="5">No leave requests.</td></tr>}</tbody></table></div>
        </>}
        {phase3Tab === "weekly-offs" && <>
          <form onSubmit={(e) => submitPhase3(e, "weekly-offs")} style={{ border: "1px solid #e1e5ec", borderRadius: 12, padding: 16, display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(180px,1fr))", gap: 12 }}>
            <h3 style={{ gridColumn: "1/-1", margin: 0 }}>Assign Weekly Offs to Employees</h3>
            <label style={{ gridColumn: "1/-1" }}>Weekly off day<select required style={inputStyle} value={weeklyOffForm.day_of_week} onChange={e=>setWeeklyOffForm(v=>({...v,day_of_week:e.target.value}))}>{["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"].map(x=><option key={x}>{x}</option>)}</select></label>
            <div style={{ gridColumn: "1/-1", border: "1px solid #e1e5ec", borderRadius: 10, padding: 12 }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap", marginBottom: 10 }}>
                <b>Select employees ({weeklyOffForm.employee_ids.length} selected)</b>
                <div style={{ display: "flex", gap: 8 }}>
                  <button type="button" onClick={() => setWeeklyOffForm(v=>({...v,employee_ids:(records.employees||[]).filter(e=>e.is_active!==false).map(e=>e.employee_id)}))}>Select all</button>
                  <button type="button" onClick={() => setWeeklyOffForm(v=>({...v,employee_ids:[]}))}>Clear</button>
                </div>
              </div>
              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(190px,1fr))", gap: 8, maxHeight: 220, overflowY: "auto" }}>
                {(records.employees||[]).filter(e=>e.is_active!==false).map(e=><label key={e.employee_id} style={{ display: "flex", alignItems: "center", gap: 8, padding: 8, border: "1px solid #edf0f4", borderRadius: 8 }}><input type="checkbox" checked={weeklyOffForm.employee_ids.includes(e.employee_id)} onChange={event=>setWeeklyOffForm(v=>({...v,employee_ids:event.target.checked?[...v.employee_ids,e.employee_id]:v.employee_ids.filter(id=>id!==e.employee_id)}))}/><span>{e.employee_name} ({e.employee_id})</span></label>)}
              </div>
            </div>
            <button disabled={saving || weeklyOffForm.employee_ids.length===0} type="submit" style={{ gridColumn: "1/-1" }}>{saving?"Saving...":"Save Weekly Off for Selected Employees"}</button>
          </form>
          <p style={{ fontSize: 12, color: "#667085" }}>The selected day becomes a recurring weekly off for each selected employee. The roster generator will exclude those employees on that weekday when generating a new roster.</p>
          <div className="tablewrap"><table><thead><tr><th>Employee</th><th>Day</th><th>Status</th><th>Action</th></tr></thead><tbody>{(records["weekly-offs"]||[]).map(x=><tr key={x.weekly_off_id}><td>{x.employee_name}</td><td>{x.day_of_week}</td><td>{x.is_active?"Active":"Inactive"}</td><td>{x.is_active&&<button type="button" onClick={()=>removePhase3Record("weekly-offs",x.weekly_off_id,"PATCH")}>Deactivate</button>}</td></tr>)}{!(records["weekly-offs"]||[]).length&&<tr><td colSpan="4">No weekly-off records.</td></tr>}</tbody></table></div>
        </>}
        {phase3Tab === "comp-offs" && <>
          <form onSubmit={(e) => submitPhase3(e, "comp-offs")} style={{ border: "1px solid #e1e5ec", borderRadius: 12, padding: 16, display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(180px,1fr))", gap: 12 }}>
            <h3 style={{ gridColumn: "1/-1", margin: 0 }}>Create Comp-Off Request</h3>
            <label>Employee<select required style={inputStyle} value={compOffForm.employee_id} onChange={e=>setCompOffForm(v=>({...v,employee_id:e.target.value}))}><option value="">Select employee</option>{(records.employees||[]).map(e=><option key={e.employee_id} value={e.employee_id}>{e.employee_name} ({e.employee_id})</option>)}</select></label>
            <label>Comp-off date<input required type="date" style={inputStyle} value={compOffForm.comp_off_date} onChange={e=>setCompOffForm(v=>({...v,comp_off_date:e.target.value}))}/></label>
            <label>Reason<input style={inputStyle} maxLength={255} value={compOffForm.reason} onChange={e=>setCompOffForm(v=>({...v,reason:e.target.value}))}/></label>
            <button disabled={saving} type="submit">{saving?"Saving...":"Create Comp-Off"}</button>
          </form>
          <div className="tablewrap"><table><thead><tr><th>Employee</th><th>Date</th><th>Reason</th><th>Status</th><th>Manager action</th></tr></thead><tbody>{(records["comp-offs"]||[]).map(x=><tr key={x.comp_off_id}><td>{x.employee_name}</td><td>{String(x.comp_off_date).slice(0,10)}</td><td>{x.reason||"—"}</td><td>{x.status}</td><td>{x.status==="Pending"?<><button type="button" onClick={()=>updatePhase3Status("comp-offs",x.comp_off_id,"Approved")}>Approve</button> <button type="button" onClick={()=>updatePhase3Status("comp-offs",x.comp_off_id,"Rejected")}>Reject</button></>:"—"}</td></tr>)}{!(records["comp-offs"]||[]).length&&<tr><td colSpan="5">No comp-off requests.</td></tr>}</tbody></table></div>
        </>}
        <p style={{ fontSize: 12, color: "#667085" }}>Leave and comp-off requests start as Pending. Only Approved leave and comp-offs are applied as roster constraints. Availability is configured for a specific employee, date and shift.</p>
      </div>
    ) : section === "coverage-rules" ? (
      <div style={{ display: "grid", gap: 16, marginTop: 16 }}>
        <div className="stats"><article><small>Coverage rules</small><strong>{rows.length}</strong></article><article><small>Brand–process combinations</small><strong>{(records["brand-processes"] || []).filter(x => x.is_active).length}</strong></article><article><small>Available shifts</small><strong>{(records.shifts || []).length}</strong></article></div>
        <form onSubmit={saveCoverageRule} style={{ border: "1px solid #e1e5ec", borderRadius: 12, padding: 16, display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(190px,1fr))", gap: 12 }}>
          <h3 style={{ gridColumn: "1/-1", margin: 0 }}>{editingCoverageId ? "Edit Coverage Rule" : "Add Coverage Rule"}</h3>
          <label style={{ display: "grid", gap: 6, fontSize: 13, fontWeight: 600 }}>Brand–Process *<select required value={coverageForm.brand_process_id} onChange={e => setCoverageForm(v => ({ ...v, brand_process_id: e.target.value }))} style={inputStyle}><option value="">Select brand–process</option>{(records["brand-processes"] || []).filter(x => x.is_active).map(x => <option key={x.brand_process_id} value={x.brand_process_id}>{x.brand_name} / {x.process_name}</option>)}</select></label>
          <label style={{ display: "grid", gap: 6, fontSize: 13, fontWeight: 600 }}>Shift *<select required value={coverageForm.shift_id} onChange={e => setCoverageForm(v => ({ ...v, shift_id: e.target.value }))} style={inputStyle}><option value="">Select shift</option>{(records.shifts || []).map(x => <option key={x.shift_id} value={x.shift_id}>{x.shift_name} ({x.start_time || "--"}–{x.end_time || "--"})</option>)}</select></label>
          <label style={{ display: "grid", gap: 6, fontSize: 13, fontWeight: 600 }}>Day of week *<select value={coverageForm.day_of_week} onChange={e => setCoverageForm(v => ({ ...v, day_of_week: e.target.value }))} style={inputStyle}>{["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"].map(d => <option key={d}>{d}</option>)}</select></label>
          <label style={{ display: "grid", gap: 6, fontSize: 13, fontWeight: 600 }}>Minimum employees *<input type="number" min="0" required value={coverageForm.min_employees} onChange={e => setCoverageForm(v => ({ ...v, min_employees: e.target.value }))} style={inputStyle}/></label>
          <label style={{ display: "grid", gap: 6, fontSize: 13, fontWeight: 600 }}>Required employees *<input type="number" min="0" required value={coverageForm.required_employees} onChange={e => setCoverageForm(v => ({ ...v, required_employees: e.target.value }))} style={inputStyle}/></label>
          <div style={{ gridColumn: "1/-1", display: "flex", gap: 8, justifyContent: "flex-end" }}>{editingCoverageId && <button type="button" style={buttonStyle} onClick={() => { setEditingCoverageId(null); setCoverageForm({ brand_process_id: "", shift_id: "", day_of_week: "Monday", min_employees: 1, required_employees: 1 }); }}>Cancel</button>}<button type="submit" disabled={saving || Number(coverageForm.required_employees) < Number(coverageForm.min_employees)}>{saving ? "Saving..." : editingCoverageId ? "Update Rule" : "Add Rule"}</button></div>
        </form>
        <div style={{ border: "1px solid #e1e5ec", borderRadius: 12, padding: 16 }}><h3 style={{ marginTop: 0 }}>Existing Coverage Rules</h3>
          {loading ? <p>Loading coverage rules...</p> : rows.length === 0 ? <p>No coverage rules found.</p> : <div className="tablewrap"><table><thead><tr><th>Brand</th><th>Process</th><th>Shift</th><th>Day</th><th>Minimum</th><th>Required</th><th>Actions</th></tr></thead><tbody>{rows.map(row => <tr key={row.coverage_id}><td>{row.brand_name}</td><td>{row.process_name}</td><td>{row.shift_name}</td><td>{row.day_of_week}</td><td>{row.min_employees}</td><td>{row.required_employees}</td><td><button type="button" style={buttonStyle} onClick={() => startEditCoverage(row)}>Edit</button> <button type="button" style={buttonStyle} onClick={() => removeCoverageRule(row)}>Delete</button></td></tr>)}</tbody></table></div>}
        </div><p style={{ fontSize: 12, color: "#667085" }}>Minimum employees is the hard lower staffing threshold. Required employees is the target staffing level. One rule is allowed for each brand–process, shift and weekday combination.</p>
      </div>
    ) : section === "working-rules" ? (
      <div style={{ display: "grid", gap: 14, marginTop: 16 }}>
        <div className="stats">
          <article><small>Brand–process combinations</small><strong>{rows.length}</strong></article>
          <article><small>Configured calendars</small><strong>{rows.filter(row => row.is_active).length}</strong></article>
        </div>
        {rows.map((row) => {
          const draft = workingRuleDrafts[row.brand_process_id] || {};
          const weekdays = [
            ["operates_monday", "Monday"], ["operates_tuesday", "Tuesday"],
            ["operates_wednesday", "Wednesday"], ["operates_thursday", "Thursday"],
            ["operates_friday", "Friday"], ["operates_saturday", "Saturday"],
            ["operates_sunday", "Sunday"],
          ];
          return <div key={row.brand_process_id} style={{ border: "1px solid #e1e5ec", borderRadius: 12, padding: 16 }}>
            <div style={{ display: "flex", justifyContent: "space-between", gap: 12, flexWrap: "wrap", alignItems: "center" }}>
              <div><b>{row.brand_name} / {row.process_name}</b><div><small>{row.brand_process_id}</small></div></div>
              <span style={{ fontSize: 12, color: row.is_active ? "#16804a" : "#a15c13" }}>{row.is_active ? "Configured" : "Not configured"}</span>
            </div>
            <p style={{ margin: "14px 0 8px", fontWeight: 650, fontSize: 13 }}>Operating days</p>
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(110px,1fr))", gap: 8 }}>
              {weekdays.map(([field, label]) => <label key={field} style={{ display: "flex", alignItems: "center", gap: 7, border: "1px solid #edf0f4", borderRadius: 8, padding: 9, fontSize: 13 }}>
                <input type="checkbox" checked={!!draft[field]} onChange={e => updateWorkingRule(row.brand_process_id, field, e.target.checked)} />
                {label}
              </label>)}
            </div>
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(190px,1fr))", gap: 12, marginTop: 14 }}>
              <label style={{ display: "grid", gap: 6, fontSize: 13, fontWeight: 600 }}>Public holiday policy
                <select value={draft.public_holiday_policy || "CLOSED"} onChange={e => updateWorkingRule(row.brand_process_id, "public_holiday_policy", e.target.value)} style={inputStyle}>
                  <option value="OPERATE">Operate on public holidays</option>
                  <option value="CLOSED">Closed on public holidays</option>
                </select>
              </label>
              <label style={{ display: "grid", gap: 6, fontSize: 13, fontWeight: 600 }}>Description
                <input value={draft.description || ""} maxLength={255} onChange={e => updateWorkingRule(row.brand_process_id, "description", e.target.value)} style={inputStyle} placeholder="Optional notes" />
              </label>
            </div>
            <div style={{ display: "flex", justifyContent: "flex-end", marginTop: 14 }}>
              <button type="button" onClick={() => saveWorkingRule(row.brand_process_id)} disabled={saving}>{saving ? "Saving..." : "Save working rules"}</button>
            </div>
          </div>;
        })}
        {rows.length === 0 && <p>No active brand–process combinations found. Create a mapping first.</p>}
      </div>
    ) : <>
    <div className="stats" style={{ marginBottom: 16 }}>
      <article><small>{masterSections.find(x => x.id === section)?.label || "Records"}</small><strong>{rows.length}</strong></article>
      <article><small>Active records</small><strong>{activeCount}</strong></article>
    </div>
    <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(220px,1fr))", gap: 14, marginBottom: 22 }}>
      <form onSubmit={submitForm} style={{ border: "1px solid #e1e5ec", borderRadius: 12, padding: 16, display: "grid", gap: 11, alignContent: "start" }}>
        <h3 style={{ margin: 0 }}>Add {masterSections.find(x => x.id === section)?.label}</h3>
        {fields[section].map(f => <label key={f.name} style={{ display: "grid", gap: 6, fontSize: 13, fontWeight: 600 }}>
          {f.label}{f.required && " *"}
          {f.type === "select" ? <select required={f.required} value={form[f.name] || ""} onChange={e => setForm(v => ({ ...v, [f.name]: e.target.value }))} style={inputStyle}>
            <option value="">{f.optional ? "None" : `Select ${f.label}`}</option>{(f.options || []).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </select> : <input required={f.required} type={f.type || "text"} min={f.type === "number" ? 1 : undefined} placeholder={f.placeholder || ""} value={form[f.name] ?? f.defaultValue ?? ""} onChange={e => setForm(v => ({ ...v, [f.name]: e.target.value }))} style={inputStyle}/>}
        </label>)}
        <button type="submit" disabled={saving || (section === "pods" && lookups.employees.length === 0)}>{saving ? "Saving..." : `Add ${masterSections.find(x => x.id === section)?.label}`}</button>
        {section === "pods" && lookups.employees.length === 0 && <small>Create employees first if you need to assign a pod lead.</small>}
      </form>
      <div style={{ border: "1px solid #e1e5ec", borderRadius: 12, padding: 16, minWidth: 0 }}>
        <h3 style={{ marginTop: 0 }}>Existing records</h3>
        {loading ? <p>Loading records...</p> : rows.length === 0 ? <p>No records found.</p> : <div style={{ display: "grid", gap: 9, maxHeight: 520, overflow: "auto" }}>
          {rows.map(row => <div key={row[idField[section]]} style={{ border: "1px solid #edf0f4", borderRadius: 9, padding: 11, display: "flex", justifyContent: "space-between", gap: 10, alignItems: "center" }}>
            <div style={{ minWidth: 0 }}><b>{row[titleField[section]] || row[idField[section]]}</b><div><small>{row[idField[section]]}{row.is_active === false ? " · Inactive" : " · Active"}</small></div>
              {section === "employees" && <small>{row.email} · {row.pod_name || row.pod_id}</small>}
              {section === "brand-processes" && <small>{row.brand_name} / {row.process_name}</small>}
              {section === "employee-eligibility" && <small>{row.employee_name} · {row.brand_name} / {row.process_name} · {row.skill_level}</small>}
            </div>
            <div style={{ display: "flex", gap: 6, flexShrink: 0 }}>
              <button type="button" style={buttonStyle} onClick={() => editRecord(row)}>Edit</button>
              {row.is_active !== false && <button type="button" style={buttonStyle} onClick={() => deactivateRecord(row)}>Deactivate</button>}
            </div>
          </div>)}
        </div>}
      </div>
    </div>
    </>}
    <p style={{ fontSize: 12, color: "#667085" }}>New brand–process mappings require operating calendar and coverage-rule configuration before they can be scheduled. Deactivation preserves historical roster allocations.</p>
  </section>;
}


export default function App() {
  const now = new Date();

  const [month, setMonth] = useState(now.getMonth() + 1);
  const [year, setYear] = useState(now.getFullYear());
  const [data, setData] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [activeView, setActiveView] = useState("company");
  const [selectedCalendarDate, setSelectedCalendarDate] = useState(null);
  const [activePage, setActivePage] = useState("roster");
  const [history, setHistory] = useState([]);
  const [historyBusy, setHistoryBusy] = useState(false);
  const [historyError, setHistoryError] = useState("");
  const [auditLogs, setAuditLogs] = useState([]);
  const [auditBusy, setAuditBusy] = useState(false);
  const [auditError, setAuditError] = useState("");
  const [absenceEmployee, setAbsenceEmployee] = useState("");
  const [absenceStartDate, setAbsenceStartDate] = useState("");
  const [absenceEndDate, setAbsenceEndDate] = useState("");
  const [absenceBusy, setAbsenceBusy] = useState(false);
  const [absenceError, setAbsenceError] = useState("");
  const [absenceResult, setAbsenceResult] = useState(null);
  const [validation, setValidation] = useState(null);
  const [validationBusy, setValidationBusy] = useState(false);
  const [validationError, setValidationError] = useState("");
  const [publishBusy, setPublishBusy] = useState(false);
  const [publishError, setPublishError] = useState("");
  const [publishMessage, setPublishMessage] = useState("");
  const [manualEditBusy, setManualEditBusy] = useState(false);
  const [manualEditMessage, setManualEditMessage] = useState("");
  const [manualEditError, setManualEditError] = useState("");
  async function loadLatestRoster() {
  try {
    setBusy(true);
    setError("");

    const response = await fetch(`${API}/roster/latest`);
    const body = await response.json();

    if (!response.ok) {
      throw new Error(body.detail || "Could not load latest roster.");
    }

    if (body.status === "NO_ROSTER") {
      setData(null);
      return;
    }

    setData(body);
    setMonth(body.month);
    setYear(body.year);
  } catch (e) {
    setError(e.message || "Could not load latest roster.");
  } finally {
    setBusy(false);
  }
}
useEffect(() => {
  loadLatestRoster();
}, []);

async function loadHistory() {
  setHistoryBusy(true);
  setHistoryError("");
  try {
    // Build this view from the audit endpoint; the absence-history route
    // is not registered in the current backend.
    const response = await fetch(`${API}/roster/audit-logs?limit=500`);
    const body = await response.json();
    if (!response.ok) {
      throw new Error(body.detail || "Could not load leave and replacement history.");
    }
    const logs = Array.isArray(body) ? body : (body.logs || body.items || body.records || body.audit_logs || body.history || []);
    const historyRows = logs.filter((row) => /ABSENCE|REPLACEMENT|LEAVE|COMP.?OFF/i.test(String(row.action || "")));
    const rows = historyRows.flatMap((row) => {
      const parseValue = (value, fallback) => {
        if (typeof value !== "string") return value ?? fallback;
        try { return JSON.parse(value); } catch { return fallback; }
      };
      const oldValue = parseValue(row.old_value, {});
      const newValue = parseValue(row.new_value, {});
      const replacements = Array.isArray(newValue)
        ? newValue
        : (Array.isArray(newValue.replacements) ? newValue.replacements : [newValue]);
      const absentId = oldValue.employee_id || oldValue.absent_employee_id || row.entity_id;
      const startDate = oldValue.start_date || oldValue.date || newValue.start_date || row.changed_at;
      const endDate = oldValue.end_date || newValue.end_date || startDate;

      // Absence replacement audit entries store replacement assignments as an array
      // inside new_value. Render one history row for each affected assignment.
      return replacements.filter((item) => item && Object.keys(item).length).map((item, index) => ({
        ...row,
        history_id: `${row.audit_id || row.entity_id || "history"}-${item.allocation_id || index}`,
        absent_employee_id: absentId,
        replacement_employee_id: item.new_employee_id || item.replacement_employee_id || item.employee_id || newValue.new_employee_id,
        start_date: item.date || startDate,
        end_date: item.date || endDate,
        roster_id: item.roster_id || newValue.roster_id || row.entity_id,
        brand_process_id: item.brand_process_id || newValue.brand_process_id,
        process_name: item.process_name || newValue.process_name,
        brand_name: item.brand_name || newValue.brand_name,
        shift_id: item.shift_id || newValue.shift_id,
        shift_name: item.shift_name || newValue.shift_name,
        recorded_at: row.changed_at,
      }));
    });
    setHistory(rows);
  } catch (e) {
    setHistoryError(e.message || "Could not load history.");
  } finally {
    setHistoryBusy(false);
  }
}

function openHistoryPage() {
  setActivePage("history");
  loadHistory();
}

async function loadAuditLogs() {
  setAuditBusy(true);
  setAuditError("");
  try {
    const response = await fetch(`${API}/roster/audit-logs?limit=500`);
    const body = await response.json();
    if (!response.ok) throw new Error(body.detail || "Could not load audit logs.");
    const logs = Array.isArray(body) ? body : (body.logs || body.items || body.records || body.audit_logs || []);
    setAuditLogs(logs);
  } catch (e) {
    setAuditError(e.message || "Could not load audit logs.");
  } finally {
    setAuditBusy(false);
  }
}

function openAuditPage() {
  setActivePage("audit");
  loadAuditLogs();
}



  
async function submitAbsence() {
  setAbsenceBusy(true);
  setAbsenceError("");
  setAbsenceResult(null);

  try {
    const rosterId = data?.saved_roster?.roster_id;

    if (!rosterId) {
      throw new Error("No saved roster found. Generate a roster first.");
    }

    if (!absenceEmployee || !absenceStartDate || !absenceEndDate) {
      throw new Error("Select an employee, start date and end date.");
    }

    if (absenceEndDate < absenceStartDate) {
      throw new Error("End date cannot be before start date.");
    }

    const response = await fetch(`${API}/roster/replace-absence`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Accept: "application/json",
      },
      body: JSON.stringify({
        roster_id: rosterId,
        employee_id: absenceEmployee,
        start_date: absenceStartDate,
        end_date: absenceEndDate,
      }),
    });

    const body = await response.json();

    if (!response.ok) {
      throw new Error(
        typeof body.detail === "string"
          ? body.detail
          : JSON.stringify(body.detail)
      );
    }

    const employeeMap = {};

    (data.pods || []).forEach((pod) => {
      (pod.employees || []).forEach((employee) => {
        employeeMap[employee.employee_id] = employee.employee_name;
      });
    });

    setData((previous) => ({
      ...previous,
      assignments: previous.assignments.map((assignment) => {
        const replacement = body.replacements.find(
          (item) => item.allocation_id === assignment.allocation_id
        );

        if (!replacement) return assignment;

        return {
          ...assignment,
          employee_id: replacement.new_employee_id,
          employee_name:
            employeeMap[replacement.new_employee_id] ||
            replacement.new_employee_id,
        };
      }),
    }));

    setAbsenceResult(body);
    setAbsenceEmployee("");
    setAbsenceStartDate("");
    setAbsenceEndDate("");

  } catch (e) {
    setAbsenceError(e.message || "Absence replacement failed.");
  } finally {
    setAbsenceBusy(false);
  }
}

  async function submitManualEdit(assignment, newEmployeeId) {
    const rosterId = data?.saved_roster?.roster_id;
    if (!rosterId || !assignment?.allocation_id || !newEmployeeId) return;
    const employee = (data.pods || []).flatMap((pod) => pod.employees || []).find((item) => item.employee_id === newEmployeeId);
    setManualEditBusy(true);
    setManualEditError("");
    setManualEditMessage("");
    try {
      const response = await fetch(`${API}/roster/${rosterId}/allocations/${assignment.allocation_id}`, {
        method: "PUT",
        headers: { "Content-Type": "application/json", Accept: "application/json" },
        body: JSON.stringify({ new_employee_id: newEmployeeId, changed_by: "Manager", remarks: "Manual roster reassignment" }),
      });
      const body = await response.json();
      if (!response.ok) throw new Error(body.detail || "Manual reassignment failed.");
      setData((previous) => ({
        ...previous,
        assignments: previous.assignments.map((item) => item.allocation_id === assignment.allocation_id
          ? { ...item, employee_id: body.new_employee_id, employee_name: body.new_employee_name || employee?.employee_name || body.new_employee_id }
          : item),
      }));
      setValidation(null);
      setManualEditMessage(`Assignment updated: ${body.old_employee_id} → ${body.new_employee_id}. Run validation again.`);
    } catch (error) {
      setManualEditError(error.message || "Manual reassignment failed.");
    } finally {
      setManualEditBusy(false);
    }
  }

  async function runValidation() {
    const rosterId = data?.saved_roster?.roster_id;
    if (!rosterId) { setValidationError("Save a roster before validating it."); return; }
    setValidationBusy(true); setValidationError(""); setValidation(null);
    try {
      const response = await fetch(`${API}/roster/${rosterId}/validate`, { method: "POST" });
      const body = await response.json();
      if (!response.ok) throw new Error(body.detail || "Roster validation failed.");
      setValidation(body);
    } catch (e) { setValidationError(e.message || "Roster validation failed."); }
    finally { setValidationBusy(false); }
  }

  async function publishRoster() {
    const rosterId = data?.saved_roster?.roster_id;
    if (!rosterId) return;
    if (data?.saved_roster?.status?.toLowerCase() === "published") return;
    setPublishBusy(true);
    setPublishError("");
    setPublishMessage("");
    try {
      const response = await fetch(`${API}/roster/${rosterId}/publish`, { method: "POST" });
      const body = await response.json();
      if (!response.ok) {
        const detail = typeof body.detail === "string" ? body.detail : body.detail?.message || "Roster publishing failed.";
        throw new Error(detail);
      }
      setData((old) => old ? ({
        ...old,
        status: "Published",
        saved_roster: { ...old.saved_roster, status: "Published" },
      }) : old);
      setValidation(body.validation || validation);
      setPublishMessage(body.message || "Roster successfully published.");
    } catch (e) {
      setPublishError(e.message || "Roster publishing failed.");
    } finally {
      setPublishBusy(false);
    }
  }

  async function generate() {
    setBusy(true);
    setError("");
    setData(null);
    setValidation(null);
    setPublishError("");
    setPublishMessage("");

    try {
      const res = await fetch(
        `${API}/roster/generate/${year}/${month}`,
        {
          method: "POST",
          headers: { Accept: "application/json" },
        }
      );

      const body = await res.json();

      if (!res.ok) {
        throw new Error(
          typeof body.detail === "string"
            ? body.detail
            : body.detail?.message || JSON.stringify(body.detail)
        );
      }

      setData(body);
      setActiveView("company");
    } catch (e) {
      setError(e.message || "Could not connect to the backend API.");
    } finally {
      setBusy(false);
    }
  }

  const assignments = data?.assignments || [];
  const rosterEmployees = (data?.pods || []).flatMap((pod) => pod.employees || []);

  const employeeCount = new Set(
    assignments.map((a) => a.employee_id)
  ).size;

  const groups = useMemo(() => ({
    pod: groupBy(
      assignments,
      (a) => a.pod_name || a.pod_id
    ),
    brand: groupBy(
      assignments,
      (a) => a.brand_name || a.brand_process_id
    ),
    process: groupBy(
      assignments,
      (a) => a.process_name || a.brand_process_id
    ),
    employee: groupBy(
      assignments,
      (a) => a.employee_name || a.employee_id
    ),
  }), [assignments]);

  const days = useMemo(() => {
    const offset = new Date(year, month - 1, 1).getDay();
    const count = new Date(year, month, 0).getDate();
    const result = Array(offset).fill(null);

    for (let d = 1; d <= count; d++) result.push(d);
    while (result.length % 7) result.push(null);

    return result;
  }, [year, month]);

  const dailyGroups = useMemo(
    () => groupBy(assignments, (a) => String(a.date).slice(0, 10)),
    [assignments]
  );

  const selectedDayAssignments = selectedCalendarDate ? (dailyGroups[selectedCalendarDate] || []) : [];

  function downloadDayAssignments() {
    if (!selectedCalendarDate || selectedDayAssignments.length === 0) return;
    const columns = [
      ["Date", a => String(a.date || "").slice(0, 10)],
      ["Employee ID", a => a.employee_id],
      ["Employee", a => a.employee_name],
      ["Brand", a => a.brand_name || a.brand_process_id],
      ["Process", a => a.process_name || a.brand_process_id],
      ["Shift", a => a.shift_name || a.shift_id],
      ["Start Time", a => a.start_time],
      ["End Time", a => a.end_time],
      ["Pod", a => a.pod_name || a.pod_id],
      ["Allocation ID", a => a.allocation_id],
    ];
    const escapeCsv = value => `"${String(value ?? "").replace(/"/g, '""')}"`;
    const csv = [columns.map(([label]) => escapeCsv(label)).join(","), ...selectedDayAssignments.map(a => columns.map(([, get]) => escapeCsv(get(a))).join(","))].join("\r\n");
    const blob = new Blob(["\uFEFF", csv], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `SmartRoster_${selectedCalendarDate}_assignments.csv`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  }

  return (
    <div className="shell">
      <header>
        <div className="logo">SR</div>
        <div>
          <b>SmartRoster</b>
          <small>Monthly workforce planning</small>
        </div>
        <span className="api">● API workspace</span>
      </header>

      <style>{`
        /* Primary page navigation */
        .page-tabs {
          display: flex;
          flex-wrap: wrap;
          align-items: center;
          gap: 10px;
          padding: 8px;
          margin: 18px 0 22px;
          width: fit-content;
          max-width: 100%;
          background: #eef2f8;
          border: 1px solid #e1e7f0;
          border-radius: 16px;
        }
        .page-tabs button {
          display: inline-flex;
          align-items: center;
          justify-content: center;
          gap: 9px;
          min-height: 44px;
          padding: 0 18px;
          border: 1px solid transparent;
          border-radius: 11px;
          background: transparent;
          color: #59677d;
          font-size: 14px;
          font-weight: 650;
          letter-spacing: .1px;
          cursor: pointer;
          transition: all .2s ease;
        }
        .page-tabs button:hover {
          background: #fff;
          color: #263f78;
          border-color: #dce4f2;
          transform: translateY(-1px);
        }
        .page-tabs button.active {
          color: #fff;
          background: linear-gradient(135deg, #243f86, #365bb0);
          border-color: #2d4c98;
          box-shadow: 0 5px 13px rgba(39, 66, 137, .22);
        }
        .page-tabs button.active svg { color: #fff; }

        /* Roster view navigation */
        .view-tabs:not(.page-tabs) {
          display: flex;
          flex-wrap: wrap;
          align-items: center;
          gap: 9px;
          padding: 0 0 14px;
          margin: 22px 0 16px;
          border-bottom: 1px solid #e4e9f1;
        }
        .view-tabs:not(.page-tabs) button {
          display: inline-flex;
          align-items: center;
          justify-content: center;
          gap: 8px;
          min-height: 42px;
          padding: 0 16px;
          border: 1px solid #dfe5ef;
          border-radius: 12px;
          background: #fff;
          color: #59677d;
          font-size: 13px;
          font-weight: 650;
          cursor: pointer;
          box-shadow: 0 2px 5px rgba(24, 39, 75, .035);
          transition: all .2s ease;
        }
        .view-tabs:not(.page-tabs) button:hover {
          color: #29498f;
          border-color: #aabbe0;
          background: #f7f9ff;
          transform: translateY(-1px);
          box-shadow: 0 5px 12px rgba(35, 61, 120, .08);
        }
        .view-tabs:not(.page-tabs) button.active {
          color: #24448e;
          background: #eaf0ff;
          border-color: #9db2e5;
          box-shadow: inset 0 0 0 1px rgba(66, 99, 174, .08), 0 3px 9px rgba(35, 61, 120, .08);
        }
        .view-tabs button svg { flex-shrink: 0; }
        .page-tabs button:focus-visible,
        .view-tabs:not(.page-tabs) button:focus-visible {
          outline: 3px solid rgba(73, 112, 207, .28);
          outline-offset: 2px;
        }
        @media (max-width: 650px) {
          .page-tabs, .view-tabs:not(.page-tabs) { width: 100%; }
          .page-tabs button, .view-tabs:not(.page-tabs) button { flex: 1 1 145px; }
        }

        .drilldown-list { display: grid; gap: 12px; }
        .drilldown-card { width: 100%; display: flex; align-items: center; gap: 16px; text-align: left; padding: 18px 20px; border: 1px solid #e4e8ef; border-radius: 14px; background: #fff; color: #202b3c; cursor: pointer; transition: border-color .18s ease, box-shadow .18s ease, transform .18s ease; }
        .drilldown-card:hover { border-color: #8ba4df; box-shadow: 0 5px 18px rgba(35, 65, 125, .09); transform: translateY(-1px); }
        .drilldown-card-title { font-weight: 650; flex: 1; }
        .drilldown-card-count { color: #68758a; font-size: 13px; }
        .drilldown-arrow { color: #304b91; font-size: 13px; font-weight: 600; }
        .back-button { border: 1px solid #d9e1ef; border-radius: 9px; padding: 9px 13px; background: #f7f9fd; color: #304b91; cursor: pointer; }
        .pod-detail-summary { display: flex; gap: 14px; margin: 8px 0 18px; flex-wrap: wrap; }
        .pod-detail-summary > div { min-width: 180px; display: grid; gap: 5px; padding: 13px 16px; border: 1px solid #e5eaf2; border-radius: 10px; }
        .pod-detail-summary small, .pod-employee-row small { color: #778399; }
        .pod-employee-list { margin: 12px 0 20px; }
        .pod-employee-list h3 { margin-bottom: 8px; }
        .pod-employee-row { display: flex; justify-content: space-between; padding: 9px 12px; border-bottom: 1px solid #edf0f5; }
        .day-clickable { width: 100%; min-width: 0; text-align: left; font: inherit; color: inherit; cursor: pointer; border: 1px solid transparent; background: transparent; display: flex; flex-direction: column; align-items: stretch; gap: 5px; padding: 8px; border-radius: 8px; }
        .day-clickable:hover { background: #f3f6ff; border-color: #b9c8ed; }
        .day-clickable:focus-visible { outline: 3px solid rgba(73,112,207,.35); outline-offset: 2px; }
        .day-selected { background: #eaf0ff!important; border-color: #6f8ed8!important; box-shadow: inset 0 0 0 1px #6f8ed8; }
        .day-view-hint { color: #31539c; font-size: 10px; opacity: .8; margin-top: 2px; }
        .selected-day-panel { margin-top: 16px; }
        .selected-day-panel .panelhead button { border: 1px solid #d8e0ee; border-radius: 8px; background: #fff; padding: 8px 12px; color: #29498f; cursor: pointer; }
        .selected-day-panel .panelhead button:disabled { opacity: .45; cursor: not-allowed; }
        @media (max-width: 650px) { .drilldown-card { align-items: flex-start; flex-direction: column; gap: 6px; } }
      `}</style>
      <main>
        <div className="heading">
          <div>
            <label>ROSTER MANAGEMENT</label>
            <h1>Monthly roster</h1>
            <p>Generate and manage your team's monthly shift allocations.</p>
          </div>
        </div>

        <nav className="view-tabs page-tabs">
          <button className={activePage === "roster" ? "active" : ""} onClick={() => setActivePage("roster")}>
            <CalendarDays size={17} /> Roster Management
          </button>
          <button className={activePage === "history" ? "active" : ""} onClick={openHistoryPage}>
            <ClipboardList size={17} /> Leave & Replacement History
          </button>
          <button className={activePage === "master" ? "active" : ""} onClick={() => setActivePage("master")}>
            <Users size={17} /> Master Data
          </button>
          <button className={activePage === "audit" ? "active" : ""} onClick={openAuditPage}>
            <History size={17} /> Audit Logs
          </button>
        </nav>

        {activePage === "roster" && <>
        <section className="controls">
          <div>
            <label>Month</label>
            <select
              value={month}
              onChange={(e) => setMonth(+e.target.value)}
            >
              {months.map((m, i) => (
                <option value={i + 1} key={m}>{m}</option>
              ))}
            </select>
          </div>

          <div>
            <label>Year</label>
            <input
              type="number"
              value={year}
              onChange={(e) => setYear(+e.target.value)}
            />
          </div>

          <button onClick={generate} disabled={busy}>
            <RefreshCw size={16} />
            {busy ? "Generating..." : "Generate roster"}
          </button>
        </section>

        {error && (
          <div className="error">
            <AlertCircle size={18} />
            {error}
          </div>
        )}

        {data && (<>
            <section className="stats">
              <article>
                <small>Roster period</small>
                <strong>{months[month - 1]} {year}</strong>
              </article>
              <article>
                <small>Employees scheduled</small>
                <strong>{employeeCount}</strong>
              </article>
              <article>
                <small>Assignments created</small>
                <strong>{assignments.length}</strong>
              </article>
              <article>
                <small>Generation status</small>
                <strong>{data.status}</strong>
              </article>
            </section>

            {data.saved_roster && (
              <p className="saved">
                <CheckCircle2 size={16} />
                Saved to database · Roster ID:{" "}
                <b>{data.saved_roster.roster_id}</b>
              </p>
            )}
              <section className="panel" style={{ marginBottom: 18 }}>
                <div className="panelhead">
                  <div><h2>Roster Validation</h2><p>Check scheduling rules and coverage before publishing.</p></div>
                  <button type="button" onClick={runValidation} disabled={validationBusy || !data.saved_roster?.roster_id}>
                    {validationBusy ? "Checking..." : "Run Roster Validation"}
                  </button>
                </div>
                {validationError && <p className="error">{validationError}</p>}
                {validation && (
                  <div style={{ display: "grid", gap: 12 }}>
                    <div className="stats">
                      <article><small>Validation</small><strong>{validation.validation_status}</strong></article>
                      <article><small>Total issues</small><strong>{validation.total_conflicts}</strong></article>
                      <article><small>Critical</small><strong>{validation.critical}</strong></article>
                      <article><small>High</small><strong>{validation.high}</strong></article>
                    </div>
                    {validation.conflicts?.length ? <div className="tablewrap"><table><thead><tr><th>Severity</th><th>Type</th><th>Employee</th><th>Date</th><th>Description</th></tr></thead><tbody>
                      {validation.conflicts.map((item, index) => <tr key={`${item.conflict_type}-${index}`}><td>{item.severity}</td><td>{item.conflict_type}</td><td>{item.employee_id || "—"}</td><td>{item.date ? String(item.date).slice(0, 10) : "—"}</td><td>{item.description}</td></tr>)}
                    </tbody></table></div> : <p><CheckCircle2 size={16} /> No conflicts found. Roster passed validation.</p>}
                  </div>
                )}
              </section>

              <section className="panel" style={{ marginBottom: 18 }}>
                <div className="panelhead">
                  <div>
                    <h2>Roster Publishing</h2>
                    <p>Finalize the monthly schedule after successful validation.</p>
                  </div>
                  {data.saved_roster?.status?.toLowerCase() === "published" ? (
                    <span className="saved"><CheckCircle2 size={16} /> Published</span>
                  ) : (
                    <button type="button" onClick={publishRoster} disabled={publishBusy || validation?.validation_status !== "PASS" || validation?.total_conflicts !== 0}>
                      {publishBusy ? "Publishing..." : "Publish Roster"}
                    </button>
                  )}
                </div>
                {data.saved_roster?.status?.toLowerCase() === "published" ? (
                  <p>This roster is published. Ordinary manual edits and absence replacements are locked.</p>
                ) : (
                  <p>{validation?.validation_status === "PASS" && validation?.total_conflicts === 0 ? "Validation passed. This roster is ready to publish." : "Run roster validation and resolve all issues before publishing."}</p>
                )}
                {publishError && <p className="error">{publishError}</p>}
                {publishMessage && <p className="saved">{publishMessage}</p>}
              </section>

              {data.saved_roster?.status?.toLowerCase() !== "published" && <section className="panel absence-panel">
  <div className="panelhead">
    <div>
      <h2>Employee Absence Replacement</h2>
      <p>
        Replace an absent employee for one day without regenerating
        the monthly roster.
      </p>
    </div>
  </div>

  <div className="controls absence-controls">
    <div>
      <label>Select Employee</label>
      <select
        value={absenceEmployee}
        onChange={(e) => setAbsenceEmployee(e.target.value)}
      >
        <option value="">Choose employee</option>

        {[...new Map(
          assignments.map((a) => [
            a.employee_id,
            {
              id: a.employee_id,
              name: a.employee_name,
            },
          ])
        ).values()].map((employee) => (
          <option key={employee.id} value={employee.id}>
            {employee.name || employee.id} ({employee.id})
          </option>
        ))}
      </select>
    </div>

    <div>
  <label>Start Date</label>
  <input
    type="date"
    value={absenceStartDate}
    min={`${year}-${String(month).padStart(2, "0")}-01`}
    max={`${year}-${String(month).padStart(2, "0")}-${String(
      new Date(year, month, 0).getDate()
    ).padStart(2, "0")}`}
    onChange={(e) => {
      setAbsenceStartDate(e.target.value);

      if (absenceEndDate && e.target.value > absenceEndDate) {
        setAbsenceEndDate("");
      }
    }}
  />
</div>

<div>
  <label>End Date</label>
  <input
    type="date"
    value={absenceEndDate}
    min={absenceStartDate || `${year}-${String(month).padStart(2, "0")}-01`}
    max={`${year}-${String(month).padStart(2, "0")}-${String(
      new Date(year, month, 0).getDate()
    ).padStart(2, "0")}`}
    onChange={(e) => setAbsenceEndDate(e.target.value)}
  />
</div>

    <button
      onClick={submitAbsence}
      disabled={absenceBusy || !absenceEmployee ||!absenceStartDate ||
  !absenceEndDate}
    >
      {absenceBusy ? "Replacing..." : "Submit Absence"}
    </button>
  </div>

  {absenceError && (
    <div className="error">
      <AlertCircle size={18} />
      {absenceError}
    </div>
  )}

  {absenceResult && (
  <div className="saved">
    <CheckCircle2 size={18} />

    <div>
      <b>Absence replacement successful</b>

      <p>
        Employee: {absenceResult.absent_employee_id}
      </p>

      <p>
        Start Date: {absenceResult.start_date}
      </p>

      <p>
        End Date: {absenceResult.end_date}
      </p>

      <p>
        Total Replacements: {absenceResult.total_replacements}
      </p>

      <p>
        Solver Status: {absenceResult.solver_status}
      </p>

      <hr />

      <b>Replacement Details</b>

      {absenceResult.replacements?.length > 0 ? (
        absenceResult.replacements.map((item) => (
          <p key={item.allocation_id}>
            {item.date}: {item.old_employee_id} →{" "}
            {item.new_employee_id}
            {" · "}
            {item.brand_process_id} / {item.shift_id}
          </p>
        ))
      ) : (
        <p>No assignments needed replacement.</p>
      )}
    </div>
  </div>
)}
</section>}
            <nav className="view-tabs">
              {views.map(({ id, label, icon: Icon }) => (
                <button
                  key={id}
                  className={activeView === id ? "active" : ""}
                  onClick={() => setActiveView(id)}
                >
                  <Icon size={17} />
                  {label}
                </button>
              ))}
            </nav>

            {manualEditBusy && <p>Saving manual reassignment...</p>}
            {manualEditError && <p style={{ color: "#b42318" }}>{manualEditError}</p>}
            {manualEditMessage && <p style={{ color: "#16804a" }}>{manualEditMessage}</p>}
            {activeView === "company" && (
              <>
                <section className="panel">
                  <div className="panelhead">
                    <div>
                      <h2>{months[month - 1]} {year}</h2>
                      <p>Company-wide monthly calendar</p>
                    </div>
                    <b>{assignments.length} assignments</b>
                  </div>

                  <div className="calendar">
                    {["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"].map((d) => (
                      <div className="weekday" key={d}>{d}</div>
                    ))}

                    {days.map((d, i) => {
                      if (!d) return <div className="day empty" key={`e${i}`} />;

                      const key = `${year}-${String(month).padStart(2, "0")}-${String(d).padStart(2, "0")}`;
                      const items = dailyGroups[key] || [];

                      return (
                        <button
                          type="button"
                          className={`day day-clickable${selectedCalendarDate === key ? " day-selected" : ""}`}
                          key={key}
                          onClick={() => setSelectedCalendarDate(key)}
                          aria-label={`View assignments for ${key}, ${items.length} assignments`}
                          aria-pressed={selectedCalendarDate === key}
                        >
                          <b>{d}</b>
                          {items.length > 0 ? (
                            <>
                              <small className="count">{items.length} assignments</small>
                              {items.slice(0, 4).map((a, j) => (
                                <span
                                  className="chip"
                                  key={`${a.employee_id}-${a.shift_id}-${j}`}
                                  title={`${a.employee_name || a.employee_id} | ${a.brand_name || ""} | ${a.process_name || ""}`}
                                >
                                  <strong>{a.employee_name || a.employee_id}</strong>
                                  <span>{a.process_name || a.brand_process_id}</span>
                                  <span>{a.shift_name || a.shift_id}</span>
                                </span>
                              ))}
                              {items.length > 4 && <small>+{items.length - 4} more</small>}
                            </>
                          ) : (
                            <small className="none">No assignments</small>
                          )}
                          <small className="day-view-hint">Click to view day</small>
                        </button>
                      );
                    })}
                  </div>
                </section>

                {selectedCalendarDate && (
                  <section className="panel selected-day-panel" aria-live="polite">
                    <div className="panelhead">
                      <div>
                        <h2>Assignments for {new Date(`${selectedCalendarDate}T00:00:00`).toLocaleDateString("en-IN", { weekday: "long", day: "numeric", month: "long", year: "numeric" })}</h2>
                        <p>{selectedDayAssignments.length} assignments on this day</p>
                      </div>
                      <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                        <button type="button" onClick={downloadDayAssignments} disabled={selectedDayAssignments.length === 0}>Download CSV</button>
                        <button type="button" onClick={() => setSelectedCalendarDate(null)}>Close</button>
                      </div>
                    </div>
                    <AssignmentTable assignments={selectedDayAssignments} employees={rosterEmployees} />
                    {selectedDayAssignments.length === 0 && <p>No assignments are scheduled for this date.</p>}
                  </section>
                )}

                <section className="panel">
                  <div className="panelhead">
                    <h2>All assignments</h2>
                  </div>
                  <AssignmentTable assignments={assignments} employees={rosterEmployees} onManualEdit={data.saved_roster?.status?.toLowerCase() !== "published" ? submitManualEdit : null} />
                </section>
              </>
            )}

            {activeView === "pod" && (
              <DrilldownView title="Pod-wise roster" kind="pod" pods={data.pods || []} assignments={assignments} employees={rosterEmployees} onManualEdit={data.saved_roster?.status?.toLowerCase() !== "published" ? submitManualEdit : null} />
            )}

            {activeView === "brand" && (
              <DrilldownView title="Brand-wise roster" kind="brand" groups={groups.brand} employees={rosterEmployees} onManualEdit={data.saved_roster?.status?.toLowerCase() !== "published" ? submitManualEdit : null} />
            )}

            {activeView === "process" && (
              <DrilldownView title="Process-wise roster" kind="process" groups={groups.process} employees={rosterEmployees} onManualEdit={data.saved_roster?.status?.toLowerCase() !== "published" ? submitManualEdit : null} />
            )}

            {activeView === "employee" && (
              <DrilldownView title="Employee-wise roster" kind="employee" groups={groups.employee} employees={rosterEmployees} onManualEdit={data.saved_roster?.status?.toLowerCase() !== "published" ? submitManualEdit : null} />
            )}
          </>
        )}

        {!data && !error && (
          <section className="empty-state">
            <div>▦</div>
            <h2>Your monthly roster will appear here</h2>
            <p>Choose a month and year, then click <b>Generate roster</b>.</p>
          </section>
        )}
        </>}

        {activePage === "master" && <MasterDataPage />}

        {activePage === "history" && (
          <section className="panel history-panel">
            <div className="panelhead">
              <div>
                <h2>Leave & Replacement History</h2>
                <p>Saved employee absences and replacement assignments</p>
              </div>
              <button onClick={loadHistory} disabled={historyBusy}>
                <RefreshCw size={16} /> {historyBusy ? "Refreshing..." : "Refresh history"}
              </button>
            </div>
            {historyError && <div className="error"><AlertCircle size={18} />{historyError}</div>}
            {historyBusy ? <p>Loading history...</p> : (
              <>
                <div className="stats">
                  <article><small>History records</small><strong>{history.length}</strong></article>
                  <article><small>Employees absent</small><strong>{new Set(history.map((r) => r.absent_employee_id || r.employee_id).filter(Boolean)).size}</strong></article>
                  <article><small>Replacement assignments</small><strong>{history.filter((r) => r.replacement_employee_id || r.new_employee_id).length}</strong></article>
                </div>
                <div className="tablewrap">
                  <table>
                    <thead><tr>
                      <th>Leave Period</th><th>Absent Employee</th><th>Replacement Employee</th>
                      <th>Brand / Process</th><th>Shift</th><th>Roster ID</th><th>Recorded At</th>
                    </tr></thead>
                    <tbody>
                      {history.map((r, i) => (
                        <tr key={r.history_id || r.allocation_id || `${r.absent_employee_id}-${r.start_date}-${i}`}>
                          <td>{r.start_date || r.date || "—"}{(r.end_date && r.end_date !== r.start_date) ? ` to ${r.end_date}` : ""}</td>
                          <td><b>{r.absent_employee_name || r.employee_name || r.absent_employee_id || r.employee_id || "—"}</b><br/><small>{r.absent_employee_id || r.employee_id || ""}</small></td>
                          <td><b>{r.replacement_employee_name || r.new_employee_name || r.replacement_employee_id || r.new_employee_id || "—"}</b><br/><small>{r.replacement_employee_id || r.new_employee_id || ""}</small></td>
                          <td>{r.brand_name || "—"} / {r.process_name || r.brand_process_id || "—"}</td>
                          <td>{r.shift_name || r.shift_id || "—"}</td>
                          <td>{r.roster_id || "—"}</td>
                          <td>{r.recorded_at || r.changed_at || "—"}</td>
                        </tr>
                      ))}
                      {history.length === 0 && <tr><td colSpan="7">No leave or replacement history found.</td></tr>}
                    </tbody>
                  </table>
                </div>
              </>
            )}
          </section>
        )}

        {activePage === "audit" && (
          <section className="panel history-panel">
            <style>{`.audit-json-cell{min-width:260px;max-width:360px;vertical-align:top;padding:12px 10px!important}.audit-value-card{background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;padding:9px 11px;min-width:220px}.audit-value-list{display:grid;gap:8px;min-width:230px}.audit-value-heading{display:block;color:#334155;margin-bottom:6px;font-size:12px}.audit-value-line{display:flex;justify-content:space-between;gap:12px;padding:4px 0;border-bottom:1px solid #e8edf3;font-size:12px;line-height:1.4}.audit-value-line:last-child{border-bottom:0}.audit-value-line span{color:#64748b;flex:1}.audit-value-line strong{color:#172033;text-align:right;overflow-wrap:anywhere;flex:1.2;font-weight:600}.audit-empty{color:#94a3b8}`}</style>
            <div className="panelhead">
              <div>
                <h2>Audit Logs</h2>
                <p>Track roster generation, manual edits, absence replacements and publishing activity.</p>
              </div>
              <button type="button" onClick={loadAuditLogs} disabled={auditBusy}>
                <RefreshCw size={16} /> {auditBusy ? "Refreshing..." : "Refresh logs"}
              </button>
            </div>
            {auditError && <div className="error"><AlertCircle size={18} />{auditError}</div>}
            {auditBusy ? <p>Loading audit logs...</p> : <>
              <div className="stats">
                <article><small>Total audit events</small><strong>{auditLogs.length}</strong></article>
                <article><small>Roster publishing</small><strong>{auditLogs.filter((r) => /PUBLISH/i.test(String(r.action || ""))).length}</strong></article>
                <article><small>Absence replacements</small><strong>{auditLogs.filter((r) => /ABSENCE|REPLACEMENT/i.test(String(r.action || ""))).length}</strong></article>
                <article><small>Manual edits</small><strong>{auditLogs.filter((r) => /MANUAL|EDIT|REASSIGN/i.test(String(r.action || ""))).length}</strong></article>
              </div>
              <div className="tablewrap">
                <table>
                  <thead><tr><th>Date &amp; time</th><th>Action</th><th>Entity</th><th>Entity ID</th><th>Changed by</th><th>Previous value</th><th>New value</th><th>Remarks</th></tr></thead>
                  <tbody>
                    {auditLogs.map((row, index) => (
                      <tr key={row.audit_id || `${row.action}-${row.changed_at}-${index}`}>
                        <td>{row.changed_at ? new Date(row.changed_at).toLocaleString() : "—"}</td>
                        <td><b>{row.action || "—"}</b></td>
                        <td>{row.entity_type || "—"}</td>
                        <td>{row.entity_id || "—"}</td>
                        <td>{row.changed_by || "—"}</td>
                        <td className="audit-json-cell"><AuditValue value={row.old_value} /></td>
                        <td className="audit-json-cell"><AuditValue value={row.new_value} /></td>
                        <td>{row.remarks || "—"}</td>
                      </tr>
                    ))}
                    {auditLogs.length === 0 && <tr><td colSpan="8">No audit records found yet.</td></tr>}
                  </tbody>
                </table>
              </div>
            </>}
          </section>
        )}
      </main>
    </div>
  );
}
