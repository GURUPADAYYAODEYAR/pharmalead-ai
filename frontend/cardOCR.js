export async function readBusinessCard(file) {
  if (file.size>5_000_000) throw new Error('Choose a JPG, PNG or WebP image under 5 MB.');
  const {createWorker}=await import('tesseract.js');
  const {default:workerPath}=await import('tesseract.js/dist/worker.min.js?url');
  const worker=await createWorker('eng',1,{workerPath:new URL(workerPath,window.location.href).href});
  try {
    const {data}=await worker.recognize(file);
    const text=data.text.trim();
    if(text.length<2) throw new Error('No readable text found. Try a sharper image or enter the details manually.');
    return text.slice(0,4000);
  } finally {
    await worker.terminate();
  }
}
