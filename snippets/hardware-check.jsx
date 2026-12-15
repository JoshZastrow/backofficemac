export const HardwareCheck = () => {
  const [rows, setRows] = useState(null);

  useEffect(() => {
    let cancelled = false;
    const detect = async () => {
      const ua = navigator.userAgentData;
      const isMac = ua ? ua.platform === "macOS" : /Macintosh/.test(navigator.userAgent);
      if (!isMac) {
        if (!cancelled) setRows([{ label: "Mac", status: "fail", text: "This browser isn't running on a Mac." }]);
        return;
      }
      let arch, version;
      try {
        ({ architecture: arch, platformVersion: version } = await ua.getHighEntropyValues(["architecture", "platformVersion"]));
      } catch {}
      const major = parseInt(version, 10);
      const memory = navigator.deviceMemory;
      const about = "Check in Apple menu > About This Mac.";
      if (cancelled) return;
      setRows([
        arch === "arm" ? { label: "Chip", status: "ok", text: "Apple Silicon" }
          : arch === "x86" ? { label: "Chip", status: "fail", text: "Intel. The VMs need Apple Silicon." }
          : { label: "Chip", status: "check", text: `You need Apple Silicon (M1 or later). Your browser hides the chip. ${about}` },
        major >= 13 ? { label: "macOS", status: "ok", text: `macOS ${version}` }
          : major > 0 ? { label: "macOS", status: "fail", text: `macOS ${version}. You need 13 or later.` }
          : { label: "macOS", status: "check", text: `You need macOS 13 or later. Your browser hides the version. ${about}` },
        memory >= 16 ? { label: "Memory", status: "ok", text: `${memory} GB or more` }
          : memory === 8 ? { label: "Memory", status: "check", text: `Your browser reports 8 GB, which some browsers show for any Mac with 8 GB or more. You need 16 GB. ${about}` }
          : memory > 0 ? { label: "Memory", status: "fail", text: `About ${memory} GB. You need 16 GB.` }
          : { label: "Memory", status: "check", text: `You need 16 GB of memory. Your browser hides it. ${about}` },
      ]);
    };
    detect();
    return () => { cancelled = true; };
  }, []);

  const icon = { ok: "✓", fail: "✗", check: "?" };
  const color = {
    ok: "text-green-600 dark:text-green-400",
    fail: "text-red-600 dark:text-red-400",
    check: "text-amber-600 dark:text-amber-400",
  };

  return (
    <div className="not-prose my-6 rounded-xl border border-zinc-200 dark:border-zinc-800 p-4">
      <p className="text-sm font-semibold text-zinc-900 dark:text-zinc-100">Your Mac</p>
      {rows === null ? (
        <p className="mt-2 text-sm text-zinc-500">Detecting…</p>
      ) : (
        <ul className="mt-2 space-y-1.5">
          {rows.map((row) => (
            <li key={row.label} className="flex gap-3 text-sm text-zinc-700 dark:text-zinc-300">
              <span className={`w-4 shrink-0 font-bold ${color[row.status]}`}>{icon[row.status]}</span>
              <span className="w-16 shrink-0 font-medium">{row.label}</span>
              <span>{row.text}</span>
            </li>
          ))}
        </ul>
      )}
      <p className="mt-3 text-xs text-zinc-500">Read from your browser. Nothing is sent anywhere.</p>
    </div>
  );
};
