Download **Converter-windows.zip**, right-click it and choose **Extract All**, then open `Converter.exe` in the extracted folder.

The folder now holds just `Converter.exe` and an `app` folder with everything it needs. Converter also checks the PC when it starts:

- If Microsoft's WebView2 component is missing, it offers to install it. Before, the window opened but didn't work.
- If it's opened inside the zip or moved away from its `app` folder, it explains what to do.

For Windows 10 and 11, 64-bit. Windows may show "Windows protected your PC", because the app isn't signed with a paid certificate.
Choose **More info**, then **Run anyway**.
