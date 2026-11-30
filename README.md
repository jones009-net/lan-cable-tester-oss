# LAN Cable Tester

A Python command-line tool that runs repeatable TCP and UDP measurements with
an independently installed [iperf3](https://software.es.net/iperf/). It offers
guided setup, scripted runs, progress output and PASS/WARN/FAIL comparisons.

The measurements describe the complete network path and its endpoints. They
are not an electrical cable certification or a guarantee of a cable category.

## Requirements

- Python 3.9 or newer for running from source.
- A separately installed iperf3 executable, on `PATH` or supplied with `--iperf`.
  This project does not distribute iperf3 or Cygwin binaries.
- For a physical test: two directly connected Ethernet interfaces, manually
  configured addresses and routing that actually sends traffic through the
  cable. A loopback run checks the workflow, not the physical cable.

## Install

### Windows (PowerShell)

Install iperf3 separately. The iperf website links to platform-specific builds;
check their source and license before use. Keep runtime libraries required by
that build alongside its executable.

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
# Use your actual external installation path:
.\.venv\Scripts\lan-cable-tester.exe --iperf 'C:\Tools\iperf3\iperf3.exe'
```

### macOS

```sh
brew install iperf3
python3 -m venv .venv
.venv/bin/python -m pip install -e '.[dev]'
.venv/bin/lan-cable-tester
```

## Run

The default run is interactive. Select the physical or loopback mode and a
comparison profile (`cat5e`, `cat6` or `cat6a`). Profiles are application-specific
comparison thresholds, not standards-based certification limits.

For a scripted loopback check, with iperf3 already on `PATH`:

```sh
lan-cable-tester --non-interactive --mode debug --cable cat6
```

For an isolated physical test, configure both interfaces first, then use their
actual addresses:

```sh
lan-cable-tester --non-interactive --cable cat6 --server-ip 192.0.2.1 --client-ip 192.0.2.2
```

`192.0.2.1` and `192.0.2.2` are documentation examples, not addresses from an
operational network. Replace them for your test setup. The default addresses
use the same examples; the tool does not change interface configuration.
Keep the test interfaces isolated from a production network.

| Option | Purpose |
| --- | --- |
| `--iperf PATH` | Path to an independently installed iperf3 executable |
| `--server-ip`, `--client-ip` | Addresses of the test interfaces |
| `--port` | Preferred port (default 5201, fallback to the next port) |
| `--mode debug` | Run over loopback without a physical cable |
| `--logdir` | Local measurement output directory (default `logs`) |
| `--udp-blocksize` | UDP block size (default 1460 bytes) |

Logs contain endpoint information. They are local runtime output and excluded
from version control. Use synthetic examples when reporting issues.

## Optional application executable

Build on the target operating system:

```sh
python -m pip install '.[release]'
python scripts/build_release.py --target windows
# On macOS, use --target macos instead.
```

The result in `dist/windows` or `dist/macos` contains the application only.
Users install iperf3 separately and provide it through `PATH` or `--iperf`.
The macOS build is ad-hoc signed, not notarized. No external binaries, private
logs or historical release archives are included in this source snapshot.

## Development

```sh
python -m pip install -e '.[dev]'
python -m pytest
ruff check .
```

## Maintainer and contribution history

[Jones-009](https://github.com/Jones-009) and
[jones009-net](https://github.com/jones009-net) are operated by the same maintainer.
See [MAINTAINERS.md](MAINTAINERS.md) for the account declaration and earlier
public diagnostic work.

## License

The code in this repository is available under the [MIT license](LICENSE).
iperf3 and separately installed runtime libraries retain their own licenses;
this repository's MIT license does not apply to them.

Repository: <https://github.com/jones009-net/lan-cable-tester-oss>
