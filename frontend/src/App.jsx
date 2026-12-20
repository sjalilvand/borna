import React, { useState } from "react";

// آدرس API: اگر هنگام build مقدار "" داده شود، پوسته same-origin سرو می‌شود
// (استقرار بدون داکر روی یک پورت از طریق FastAPI)؛ در dev بدون متغیر، پیش‌فرض 8000
const RAW_API = import.meta.env.VITE_API_URL;
const API = RAW_API === "" ? "" : (RAW_API || "http://127.0.0.1:8000");

const APPS = [
  { id: "shell", label: "پوسته کامل Borna 13 (HUD)", path: "/" },
  { id: "manager", label: "مدیر (Manager)", path: "/manager.html" },
  { id: "suite", label: "سوئیت (Suite)", path: "/suite.html" },
  { id: "connect", label: "شبکه اتصال (Connect)", path: "/integration.html" },
  { id: "process", label: "فرآیند (Experts Process)", path: "/experts/process.html" },
  { id: "rems", label: "تعالی REMS", path: "/experts/rems.html" },
  { id: "rems-preview", label: "پیش‌نمایش REMS", path: "/experts/rems-preview.html" },
  { id: "council", label: "شورای خبرگان", path: "/experts/council.html" },
  { id: "workspace", label: "میز کار خبرگان", path: "/experts/workspace.html" },
];

export default function App() {
  const [active, setActive] = useState(APPS[0]);

  return (
    <div style={{ display: "flex", flexDirection: "column", height: "100vh", background: "#142b42", color: "#fff" }}>
      <header style={{ display: "flex", alignItems: "center", gap: 8, padding: "8px 14px", overflowX: "auto", borderBottom: "1px solid #2b4966" }}>
        <strong style={{ whiteSpace: "nowrap", marginLeft: 8 }}>برنا ۱۳ (کامل)</strong>
        {APPS.map((a) => (
          <button
            key={a.id}
            onClick={() => setActive(a)}
            style={{
              padding: "6px 12px",
              borderRadius: 8,
              border: "1px solid #3c6082",
              background: active.id === a.id ? "#a35a72" : "#1d3852",
              color: "#fff",
              cursor: "pointer",
              whiteSpace: "nowrap",
              fontSize: 13,
            }}
          >
            {a.label}
          </button>
        ))}
        <a
          href={`${API}${active.path}`}
          target="_blank"
          rel="noreferrer"
          style={{ marginRight: "auto", color: "#eab3bd", textDecoration: "none", whiteSpace: "nowrap", fontSize: 13 }}
        >
          باز کردن در تب جدید ↗
        </a>
      </header>
      <iframe
        title={active.label}
        src={`${API}${active.path}`}
        style={{ flex: 1, width: "100%", border: 0, background: "#fff" }}
      />
    </div>
  );
}
