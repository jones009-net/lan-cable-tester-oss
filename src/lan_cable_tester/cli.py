from __future__ import annotations

import argparse
import re
import shutil
import socket
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Thresholds:
    tcp_min: float
    udp_loss_max: float
    udp_jitter_max: float


THRESHOLDS = {
    "cat5e": Thresholds(tcp_min=920.0, udp_loss_max=0.05, udp_jitter_max=0.20),
    "cat6": Thresholds(tcp_min=930.0, udp_loss_max=0.02, udp_jitter_max=0.10),
    "cat6a": Thresholds(tcp_min=930.0, udp_loss_max=0.02, udp_jitter_max=0.10),
}


@dataclass
class UdpMetrics:
    jitter_ms: float | None
    loss_pct: float | None


@dataclass
class TestConfig:
    server_ip: str
    client_ip: str
    port: int
    cable: str
    thresholds: Thresholds
    iperf_path: str
    logdir: Path
    udp_blocksize: int
    debug_mode: bool


def resolve_default_iperf_path() -> str:
    """Resolve an independently installed iperf3 executable from PATH."""
    if sys.platform == "win32":
        candidates = ["iperf3.exe", "iperf3"]
    else:
        candidates = ["iperf3"]

    for candidate in candidates:
        from_path = shutil.which(candidate)
        if from_path:
            return from_path

    return candidates[0]


def _extract_last_receiver_line(log_path: Path) -> str:
    lines = log_path.read_text(encoding="utf-8", errors="ignore").splitlines()
    receiver_lines = [line for line in lines if "receiver" in line.lower()]
    if not receiver_lines:
        return ""
    return receiver_lines[-1]


def parse_tcp_mbit(receiver_line: str) -> float | None:
    match = re.search(r"(\d+(?:[\.,]\d+)?)\s*Mbits/sec", receiver_line)
    if not match:
        return None
    return float(match.group(1).replace(",", "."))


def parse_udp_metrics(receiver_line: str) -> UdpMetrics:
    jitter_match = re.search(r"(\d+(?:[\.,]\d+)?)\s*ms", receiver_line)
    loss_match = re.search(r"\((\d+(?:[\.,]\d+)?)%\)", receiver_line)
    jitter = float(jitter_match.group(1).replace(",", ".")) if jitter_match else None
    loss = float(loss_match.group(1).replace(",", ".")) if loss_match else None
    return UdpMetrics(jitter_ms=jitter, loss_pct=loss)


def _evaluate_udp_profile(
    label: str,
    metrics: UdpMetrics,
    thresholds: Thresholds,
    result: str,
    notes: list[str],
) -> str:
    if metrics.loss_pct is None or metrics.jitter_ms is None:
        notes.append(f"UDP-Metriken ({label}) konnten nicht gelesen werden")
        return "FAIL"

    if metrics.loss_pct > thresholds.udp_loss_max or metrics.jitter_ms > thresholds.udp_jitter_max:
        if result != "FAIL":
            result = "WARN"
        notes.append(f"UDP {label} auffaellig")

    if (
        metrics.loss_pct > (thresholds.udp_loss_max * 3)
        or metrics.jitter_ms > (thresholds.udp_jitter_max * 5)
    ):
        notes.append(f"UDP {label} deutlich schlecht")
        return "FAIL"

    return result


def detect_result(
    tcp_mbit: float | None,
    udp_stable: UdpMetrics,
    udp_stress: UdpMetrics,
    thresholds: Thresholds,
) -> tuple[str, list[str]]:
    result = "PASS"
    notes: list[str] = []

    if tcp_mbit is None:
        result = "FAIL"
        notes.append("TCP-Metrik konnte nicht gelesen werden")
    elif tcp_mbit < thresholds.tcp_min:
        result = "WARN"
        notes.append(f"TCP unter {thresholds.tcp_min:.0f} Mbit/s")

    result = _evaluate_udp_profile("Stabil", udp_stable, thresholds, result, notes)
    result = _evaluate_udp_profile("Stress", udp_stress, thresholds, result, notes)

    return result, notes


def _format_float(value: float | None, digits: int) -> str:
    return "n/a" if value is None else f"{value:.{digits}f}"


def _choose_free_port(preferred: int) -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        if sock.connect_ex(("127.0.0.1", preferred)) != 0:
            return preferred
    return preferred + 1


def _print_header(debug_mode: bool) -> None:
    print("=" * 58)
    print("       ETHERNET KABELTEST (2x 1G Ports, Direktkabel)")
    print("=" * 58)
    if debug_mode:
        print("DEBUG-MODUS AKTIV: Tests laufen ueber localhost.")
        print("Damit kann der Ablauf ohne echte Adapter/Kabel getestet werden.")
    print()


def _show_adapter_hint() -> None:
    print("VERBINDUNG:")
    print("   [LAN Port 1] ======= TEST-KABEL ======= [LAN Port 2]")
    print()
    print("IP-Konfiguration (Normal-Modus):")
    print("  Beispiel Port 1 IPv4: 192.0.2.1 / 255.255.255.0")
    print("  Beispiel Port 2 IPv4: 192.0.2.2 / 255.255.255.0")
    print("  Gateway bei beiden leer lassen")
    print("  Win+R -> ncpa.cpl")
    print()


def _print_adapter_list_if_possible(debug_mode: bool) -> None:
    if debug_mode:
        print("Adaptercheck in Debug-Modus uebersprungen.\n")
        return

    if sys.platform != "win32":
        print("Adapterliste nur unter Windows verfuegbar.\n")
        return

    powershell = shutil.which("powershell") or shutil.which("pwsh")
    if not powershell:
        print("PowerShell nicht gefunden, Adapterliste uebersprungen.\n")
        return

    print("--- Adapterliste (nur Status 'Up') ---")
    proc = subprocess.run(
        [
            powershell,
            "-NoProfile",
            "-Command",
            "Get-NetAdapter | Where-Object Status -eq 'Up' | "
            "Select-Object Name,LinkSpeed | Format-Table -AutoSize",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.stdout.strip():
        print(proc.stdout.rstrip())
    else:
        print("(Keine aktiven Adapter gefunden.)")
    print("-" * 36)
    print()


def _prompt_yes_no(prompt: str) -> bool:
    while True:
        answer = input(prompt).strip().lower()
        if answer in {"j", "ja", "y", "yes"}:
            return True
        if answer in {"n", "nein", "no"}:
            return False
        print("Bitte J oder N eingeben.")


def _prompt_cable() -> str:
    valid = {
        "1": "cat5e",
        "2": "cat6",
        "3": "cat6a",
        "cat5e": "cat5e",
        "cat6": "cat6",
        "cat6a": "cat6a",
    }
    while True:
        print("Kabelart (1/2/3 oder cat5e/cat6/cat6a):")
        print("  1 = Cat5e")
        print("  2 = Cat6")
        print("  3 = Cat6a")
        raw = input("Eingabe: ").strip().lower().replace('"', "")
        cable = valid.get(raw)
        if cable:
            return cable
        print("Ungueltig. Bitte nochmal.\n")


def _build_config_from_args(args: argparse.Namespace) -> TestConfig:
    cable = args.cable.lower()
    thresholds = THRESHOLDS[cable]
    logdir = Path(args.logdir)
    logdir.mkdir(parents=True, exist_ok=True)
    port = _choose_free_port(args.port)
    return TestConfig(
        server_ip=args.server_ip,
        client_ip=args.client_ip,
        port=port,
        cable=cable,
        thresholds=thresholds,
        iperf_path=args.iperf,
        logdir=logdir,
        udp_blocksize=args.udp_blocksize,
        debug_mode=args.mode == "debug",
    )


def _run_interactive(args: argparse.Namespace) -> TestConfig | None:
    mode = input("Modus waehlen (1=Normal, 2=Debug): ").strip()
    if mode not in {"1", "2"}:
        print("Ungueltige Eingabe. Bitte 1 oder 2 nutzen.")
        return None

    debug_mode = mode == "2"
    args.mode = "debug" if debug_mode else "normal"
    if debug_mode:
        args.server_ip = "127.0.0.1"
        args.client_ip = "127.0.0.1"

    _print_header(debug_mode=debug_mode)
    _show_adapter_hint()
    _print_adapter_list_if_possible(debug_mode=debug_mode)

    if not debug_mode:
        if not _prompt_yes_no("Hast du IPs gesetzt und Kabel direkt gesteckt? (J/N): "):
            print("OK - Bitte erst IPs setzen + Kabel direkt verbinden.")
            return None

    args.cable = _prompt_cable()
    return _build_config_from_args(args)


def run_with_progress(label: str, seconds: int, cmd: list[str], log_path: Path) -> int:
    print(f"\n--- {label} ({seconds}s) ---")
    with log_path.open("w", encoding="utf-8") as log_file:
        process = subprocess.Popen(cmd, stdout=log_file, stderr=subprocess.STDOUT)
        start = time.monotonic()
        while process.poll() is None:
            elapsed = int(time.monotonic() - start)
            pct = min(100, int((elapsed / seconds) * 100)) if seconds > 0 else 100
            bar_count = min(20, pct // 5)
            bar = "#" * bar_count + "-" * (20 - bar_count)
            print(f"\rFortschritt: [{bar}] {pct:3d}%", end="", flush=True)
            time.sleep(1)
        print("\rFortschritt: [####################] 100%")
        return process.returncode


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="LAN Cable Tester")
    parser.add_argument("--server-ip", default="192.0.2.1")
    parser.add_argument("--client-ip", default="192.0.2.2")
    parser.add_argument("--port", type=int, default=5201)
    parser.add_argument("--cable", choices=["cat5e", "cat6", "cat6a"])
    parser.add_argument("--mode", choices=["normal", "debug"], default="normal")
    parser.add_argument("--non-interactive", action="store_true")
    parser.add_argument("--iperf", default=resolve_default_iperf_path())
    parser.add_argument("--logdir", default="logs")
    parser.add_argument("--udp-blocksize", type=int, default=1460)
    return parser


def _print_test_plan(cfg: TestConfig) -> None:
    print("=" * 58)
    print(f"Start: Kabelart {cfg.cable.upper()} | Modus: {'DEBUG' if cfg.debug_mode else 'NORMAL'}")
    print(f"iPerf Port: {cfg.port}")
    print("Zielwerte:")
    print(f" - TCP Max >= {cfg.thresholds.tcp_min:.0f} Mbit/s")
    print(
        " - UDP Loss <= "
        f"{cfg.thresholds.udp_loss_max}% | UDP Jitter <= {cfg.thresholds.udp_jitter_max} ms"
    )
    print("=" * 58)


def _wait_for_user_before_exit(non_interactive: bool) -> None:
    if non_interactive or not sys.stdin.isatty():
        return
    input("\nDruecke Enter zum Beenden...")


def main() -> int:
    args = build_parser().parse_args()

    if shutil.which(args.iperf) is None:
        print(f"FEHLER: '{args.iperf}' nicht gefunden.")
        print("Installiere iperf3 separat und ergaenze PATH oder nutze --iperf DATEIPFAD.")
        _wait_for_user_before_exit(args.non_interactive)
        return 1

    if args.non_interactive:
        if not args.cable:
            print("FEHLER: --cable ist mit --non-interactive erforderlich.")
            _wait_for_user_before_exit(args.non_interactive)
            return 1
        if args.mode == "debug":
            args.server_ip = "127.0.0.1"
            args.client_ip = "127.0.0.1"
        config = _build_config_from_args(args)
    else:
        config = _run_interactive(args)
        if config is None:
            _wait_for_user_before_exit(args.non_interactive)
            return 0

    stamp = time.strftime("%Y%m%d_%H%M%S")
    tcp_log = config.logdir / f"tcp_{stamp}.txt"
    udp1_log = config.logdir / f"udp_stabil_{stamp}.txt"
    udp2_log = config.logdir / f"udp_stress_{stamp}.txt"
    server_log = config.logdir / f"server_{stamp}.txt"

    _print_test_plan(config)

    print("Starte iPerf3 Server...")
    server_out = server_log.open("w", encoding="utf-8")
    server = subprocess.Popen(
        [config.iperf_path, "-s", "-B", config.server_ip, "-p", str(config.port)],
        stdout=server_out,
        stderr=subprocess.STDOUT,
    )

    time.sleep(2)

    try:
        run_with_progress(
            "TCP Max Throughput",
            30,
            [
                config.iperf_path,
                "-c",
                config.server_ip,
                "-B",
                config.client_ip,
                "-p",
                str(config.port),
                "-t",
                "30",
                "-P",
                "4",
            ],
            tcp_log,
        )
        run_with_progress(
            "UDP Stabilitaet",
            120,
            [
                config.iperf_path,
                "-c",
                config.server_ip,
                "-B",
                config.client_ip,
                "-p",
                str(config.port),
                "-u",
                "-b",
                "400M",
                "-l",
                str(config.udp_blocksize),
                "-t",
                "120",
            ],
            udp1_log,
        )
        run_with_progress(
            "UDP Stress",
            60,
            [
                config.iperf_path,
                "-c",
                config.server_ip,
                "-B",
                config.client_ip,
                "-p",
                str(config.port),
                "-u",
                "-b",
                "900M",
                "-l",
                str(config.udp_blocksize),
                "-t",
                "60",
            ],
            udp2_log,
        )
    finally:
        server.terminate()
        server.wait(timeout=5)
        server_out.close()

    tcp_line = _extract_last_receiver_line(tcp_log)
    udp1_line = _extract_last_receiver_line(udp1_log)
    udp2_line = _extract_last_receiver_line(udp2_log)

    tcp_mbit = parse_tcp_mbit(tcp_line)
    udp_stable = parse_udp_metrics(udp1_line)
    udp_stress = parse_udp_metrics(udp2_line)

    result, notes = detect_result(tcp_mbit, udp_stable, udp_stress, config.thresholds)

    print("\n=== AUSWERTUNG ===")
    print(f"Logs:\n TCP : {tcp_log}\n UDP1: {udp1_log}\n UDP2: {udp2_log}")
    print(f"TCP Max Throughput : {_format_float(tcp_mbit, 1)} Mbit/s")
    print(
        "UDP Stabil (400M)  : "
        f"Loss {_format_float(udp_stable.loss_pct, 4)}% | Jitter {_format_float(udp_stable.jitter_ms, 3)} ms"
    )
    print(
        "UDP Stress (900M)  : "
        f"Loss {_format_float(udp_stress.loss_pct, 4)}% | Jitter {_format_float(udp_stress.jitter_ms, 3)} ms"
    )
    print(f"ERGEBNIS: {result}")
    if notes:
        print("Hinweis: " + ", ".join(notes))
    else:
        print("Bewertung: Messwerte innerhalb der gewaehlten Vergleichsschwellen.")

    _wait_for_user_before_exit(args.non_interactive)
    return 0 if result in {"PASS", "WARN"} else 2


if __name__ == "__main__":
    raise SystemExit(main())
