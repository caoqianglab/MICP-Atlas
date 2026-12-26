# Installation and verification

[Project overview](../README.md) · [User guide](guide.md) · [Release files](https://github.com/caoqianglab/MICP-Atlas/releases/tag/v2.1.1)

## Portable edition for Windows x64

Download [MICP Atlas 2.1.1 for Windows](https://github.com/caoqianglab/MICP-Atlas/releases/download/v2.1.1/MICP-Atlas-2.1.1-Windows-x64.zip). The archive contains the application, the embedded Python 3.13.12 runtime, the guide and the test suite. Extract all files to a writable folder and launch **Start MICP Atlas.cmd**. Use **Verify Atlas.cmd** to run the automated checks locally.

To compare the downloaded ZIP with the release checksums, open PowerShell in the download directory and run the following command. Compare the hash with the matching line in [SHA256SUMS.txt](https://github.com/caoqianglab/MICP-Atlas/releases/download/v2.1.1/SHA256SUMS.txt).

```powershell
Get-FileHash -Algorithm SHA256 -LiteralPath '.\MICP-Atlas-2.1.1-Windows-x64.zip'
```

## Source edition

For an existing Python 3.11, 3.12 or 3.13 environment, use the [source archive](https://github.com/caoqianglab/MICP-Atlas/releases/download/v2.1.1/MICP-Atlas-2.1.1-Source.zip) or clone the repository. GitHub's Code menu also supplies a source snapshot. The application uses the standard library. Run the following commands separately from the directory that contains `py` and `web`.

```shell
python -B -X utf8 -m unittest discover -s tests -v
python -B -X utf8 py/app.py
```

The service binds to the local computer. If the browser does not open automatically, use the address printed in the console. Use **Exit workbench** to stop the service. To update a previous installation, save the active project, export a ZIP and exit. Extract the new release into its own directory and restore the exported `project.json`. Keep a backup of the previous `local` directory.

## Verification of an exported project

Use the release that produced the archive. Run the following command from the source directory, replacing the example path with the project archive.

```shell
python -B -X utf8 workflow/verify.py "path/to/project.zip"
```

On Windows, use the bundled runtime from the extracted application folder.

```powershell
.\runtime\python.exe -B -X utf8 workflow\verify.py "path\to\project.zip"
```

Append `--r` for independent numerical checks in base R. This option uses `Rscript` on the system path. The [verification specification](analysis.md#export-and-independent-verification) describes the file manifest, reconstruction and numerical comparisons.
