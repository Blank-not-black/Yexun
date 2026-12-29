// Local stdin/stdout bridge to Windows.Media.Ocr. No temporary image files.
using System;
using System.Linq;
using System.Text;
using System.Web.Script.Serialization;
using Windows.Globalization;
using Windows.Graphics.Imaging;
using Windows.Media.Ocr;
using Windows.Storage.Streams;
class NativeOCR {
    static T Wait<T>(Windows.Foundation.IAsyncOperation<T> op) {
        while (op.Status == Windows.Foundation.AsyncStatus.Started) System.Threading.Thread.Sleep(2);
        return op.GetResults();
    }
    static void Main(string[] args) {
        Console.OutputEncoding = new UTF8Encoding(false);
        var engine = OcrEngine.TryCreateFromLanguage(new Language(args.Length > 0 ? args[0] : "zh-Hans-CN"))
                    ?? OcrEngine.TryCreateFromUserProfileLanguages();
        if (engine == null) return;
        var js = new JavaScriptSerializer { MaxJsonLength = 32000000 };
        Console.WriteLine("OCR init completed.");
        string s;
        while ((s = Console.ReadLine()) != null) {
            try {
                using (var stream = new InMemoryRandomAccessStream()) {
                    using (var writer = new DataWriter(stream)) {
                        writer.WriteBytes(Convert.FromBase64String(s));
                        Wait<uint>(writer.StoreAsync());
                        writer.DetachStream();
                    }
                    stream.Seek(0);
                    var decoder = Wait(BitmapDecoder.CreateAsync(stream));
                    using (var bmp = Wait(decoder.GetSoftwareBitmapAsync(BitmapPixelFormat.Bgra8, BitmapAlphaMode.Ignore))) {
                        var result = Wait(engine.RecognizeAsync(bmp));
                        var lines = result.Lines.Where(l => l.Words.Count > 0).Select(l => new {
                            text = l.Text, box = new [] {
                                new [] { l.Words.Min(w => w.BoundingRect.Left), l.Words.Min(w => w.BoundingRect.Top) },
                                new [] { l.Words.Max(w => w.BoundingRect.Right), l.Words.Max(w => w.BoundingRect.Bottom) }
                            }
                        });
                        Console.WriteLine(js.Serialize(new { code = 100, data = lines }));
                    }
                }
            } catch (Exception ex) { Console.Error.WriteLine(ex); Console.WriteLine("{\"code\":500}"); }
        }
    }
}
