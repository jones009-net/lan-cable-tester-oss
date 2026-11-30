import socket
from pathlib import Path

from lan_cable_tester.cli import (
    THRESHOLDS,
    UdpMetrics,
    _choose_free_port,
    _wait_for_user_before_exit,
    resolve_default_iperf_path,
    build_parser,
    detect_result,
    parse_tcp_mbit,
    parse_udp_metrics,
)


def test_parse_tcp_mbit_supports_comma_decimal() -> None:
    line = "[  5]   0.00-30.00  sec  3.25 GBytes  931,2 Mbits/sec  receiver"
    assert parse_tcp_mbit(line) == 931.2


def test_parse_udp_metrics_reads_loss_and_jitter() -> None:
    line = "[  5]   0.00-60.00  sec  6.20 GBytes  888 Mbits/sec  0.08 ms  0/100000 (0.0%)  receiver"
    metrics = parse_udp_metrics(line)
    assert metrics.jitter_ms == 0.08
    assert metrics.loss_pct == 0.0


def test_detect_result_pass() -> None:
    result, notes = detect_result(
        tcp_mbit=935,
        udp_stable=UdpMetrics(jitter_ms=0.02, loss_pct=0.0),
        udp_stress=UdpMetrics(jitter_ms=0.08, loss_pct=0.01),
        thresholds=THRESHOLDS["cat6"],
    )
    assert result == "PASS"
    assert notes == []


def test_detect_result_warn_when_tcp_low() -> None:
    result, notes = detect_result(
        tcp_mbit=900,
        udp_stable=UdpMetrics(jitter_ms=0.02, loss_pct=0.0),
        udp_stress=UdpMetrics(jitter_ms=0.08, loss_pct=0.01),
        thresholds=THRESHOLDS["cat6"],
    )
    assert result == "WARN"
    assert any("TCP unter" in note for note in notes)


def test_detect_result_fail_when_udp_metrics_missing() -> None:
    result, notes = detect_result(
        tcp_mbit=940,
        udp_stable=UdpMetrics(jitter_ms=None, loss_pct=0.0),
        udp_stress=UdpMetrics(jitter_ms=0.08, loss_pct=0.01),
        thresholds=THRESHOLDS["cat6"],
    )
    assert result == "FAIL"
    assert any("konnten nicht gelesen" in note for note in notes)


def test_choose_free_port_switches_when_port_is_used() -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        sock.listen(1)
        busy_port = sock.getsockname()[1]
        assert _choose_free_port(busy_port) == busy_port + 1


def test_parser_accepts_new_flags() -> None:
    parser = build_parser()
    args = parser.parse_args(["--non-interactive", "--mode", "debug", "--cable", "cat6"])
    assert args.non_interactive is True
    assert args.mode == "debug"
    assert args.cable == "cat6"


def test_wait_for_user_before_exit_skips_non_interactive(monkeypatch) -> None:
    called = False

    def fake_input(_prompt: str) -> str:
        nonlocal called
        called = True
        return ""

    monkeypatch.setattr("builtins.input", fake_input)
    _wait_for_user_before_exit(non_interactive=True)
    assert called is False


def test_resolve_default_iperf_path_uses_external_binary(monkeypatch, tmp_path: Path) -> None:
    bundled = tmp_path / "iperf3"
    bundled.write_text("binary")

    monkeypatch.setattr("sys._MEIPASS", str(tmp_path), raising=False)
    monkeypatch.setattr("sys.platform", "linux")
    external = str(tmp_path / "external" / "iperf3")
    monkeypatch.setattr("shutil.which", lambda _name: external)

    assert resolve_default_iperf_path() == external


def test_resolve_default_iperf_path_does_not_use_frozen_payload(monkeypatch, tmp_path: Path) -> None:
    (tmp_path / "iperf3").write_text("not-an-executable")
    monkeypatch.setattr("sys._MEIPASS", str(tmp_path), raising=False)
    monkeypatch.setattr("sys.platform", "linux")
    monkeypatch.setattr("shutil.which", lambda _name: None)

    assert resolve_default_iperf_path() == "iperf3"
