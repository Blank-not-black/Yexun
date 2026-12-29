@echo off
setlocal
pushd "%~dp0"
set "FX=%SystemRoot%\Microsoft.NET\Framework64\v4.0.30319"
set "WM=%SystemRoot%\System32\WinMetadata"
"%FX%\csc.exe" /nologo /target:exe /platform:x64 /out:NativeOCR.exe /r:System.Web.Extensions.dll /r:System.Runtime.dll /r:System.Runtime.WindowsRuntime.dll /r:"%WM%\Windows.Foundation.winmd" /r:"%WM%\Windows.Globalization.winmd" /r:"%WM%\Windows.Graphics.winmd" /r:"%WM%\Windows.Storage.winmd" /r:"%WM%\Windows.Media.winmd" NativeOCR.cs
set "RC=%ERRORLEVEL%"
popd
exit /b %RC%
