/**
 * ShotList Generator — 구글 시트 썸네일 넣기 (초안, 아직 구글 시트에서 실행해 검증하지 않음)
 *
 * 사용법
 *  1) ShotList Generator가 만든 <에피소드>/thumbs 폴더를 구글 드라이브에 올린다(manifest.csv 포함).
 *  2) 대상 구글 시트에서 확장 프로그램 > Apps Script 를 열어 이 파일 내용을 붙여 넣고 저장한다.
 *  3) 시트를 새로고침하면 'ShotList' 메뉴가 생긴다. '썸네일 넣기'에서 폴더 링크·열·시작 행을 지정해 실행한다.
 *
 * 원칙: 분석 결과나 영상은 쓰지 않는다. 사용자가 지정한 드라이브 폴더의 썸네일만 읽고, 이 도구가 넣은 이미지만 교체한다.
 * 컷 번호가 겹치거나 맞는 짝이 없으면 자동으로 넣지 않고 결과 보고에 적는다.
 */
const TAG = 'shotlist:';           // 이 스크립트가 넣은 이미지 표시(대체 텍스트 제목 앞부분)
const KEY = 'shotlist.settings';

function onOpen() {
  SpreadsheetApp.getUi().createMenu('ShotList')
    .addItem('썸네일 넣기…', 'showDialog')
    .addItem('썸네일 크기 맞추기(셀 크기에 맞춤)', 'fitAll')
    .addToUi();
}

function showDialog() {
  const html = HtmlService.createHtmlOutput(DIALOG_HTML).setWidth(460).setHeight(560);
  SpreadsheetApp.getUi().showModalDialog(html, '썸네일 넣기');
}

function getSettings() {
  const saved = PropertiesService.getDocumentProperties().getProperty(KEY);
  return saved ? JSON.parse(saved) : { folder: '', mode: 'key', keyCol: 'B', startRow: 6, thumbCol: 'F', style: 'over', colWidth: 320, rowHeight: 180 };
}

// ---- 실행 ----
function run(s) {
  PropertiesService.getDocumentProperties().setProperty(KEY, JSON.stringify(s));
  const sheet = SpreadsheetApp.getActiveSheet();
  const folder = DriveApp.getFolderById(folderId_(s.folder));
  const manifest = readManifest_(folder);
  const files = {};
  const it = folder.getFiles();
  while (it.hasNext()) { const f = it.next(); files[f.getName()] = f; }

  const startRow = Number(s.startRow), thumbCol = colIndex_(s.thumbCol), keyCol = colIndex_(s.keyCol);
  const report = { inserted: 0, replaced: 0, padded: [], noThumb: [], dupSheet: [], dupThumb: [], missingFile: [], failedInCell: 0 };
  const jobs = s.mode === 'order' ? jobsByOrder_(manifest, startRow, report) : jobsByKey_(sheet, manifest, startRow, keyCol, report);

  // 크기: 사용자가 열 너비·행 높이를 넣었으면 일괄 적용한다(칸 크기를 키우면 썸네일도 따라 커진다).
  if (s.colWidth) sheet.setColumnWidth(thumbCol, Number(s.colWidth));
  if (s.rowHeight && jobs.length) {
    const rows = jobs.map(j => j.row);
    const first = Math.min.apply(null, rows), last = Math.max.apply(null, rows);
    sheet.setRowHeights(first, last - first + 1, Number(s.rowHeight));
  }

  jobs.forEach(job => {
    const file = files[job.entry.filename];
    if (!file) { report.missingFile.push(job.entry.filename); return; }
    removeOurs_(sheet, job.row, thumbCol) && report.replaced++;
    const bytes = file.getBlob().getBytes();
    let done = false;
    if (s.style === 'cell') {       // 셀 안 이미지: 칸 크기에 자동으로 맞춰진다(미검증)
      try {
        const uri = 'data:image/jpeg;base64,' + Utilities.base64Encode(bytes);
        const image = SpreadsheetApp.newCellImage().setSourceUrl(uri).setAltTextTitle(TAG + job.entry.filename).build();
        sheet.getRange(job.row, thumbCol).setValue(image);
        done = true;
      } catch (e) { report.failedInCell++; }
    }
    if (!done) {                    // 셀 위 이미지
      const image = sheet.insertImage(file.getBlob(), thumbCol, job.row, 4, 4);
      image.setAltTextTitle(TAG + job.entry.filename);
      fit_(sheet, image, thumbCol, job.row);
    }
    report.inserted++;
  });
  return summary_(report, jobs.length);
}

function fitAll() {
  const sheet = SpreadsheetApp.getActiveSheet();
  let n = 0;
  sheet.getImages().forEach(img => {
    if ((img.getAltTextTitle() || '').indexOf(TAG) === 0) {
      const c = img.getAnchorCell();
      fit_(sheet, img, c.getColumn(), c.getRow());
      n++;
    }
  });
  SpreadsheetApp.getUi().alert('썸네일 ' + n + '개를 현재 칸 크기에 맞췄습니다.');
}

// ---- 짝 맞추기 ----
function jobsByKey_(sheet, manifest, startRow, keyCol, report) {
  const byLabel = {};
  manifest.forEach(e => { (byLabel[e.label] = byLabel[e.label] || []).push(e); });
  const last = sheet.getLastRow();
  const values = last >= startRow ? sheet.getRange(startRow, keyCol, last - startRow + 1, 1).getDisplayValues() : [];
  const seenSheet = {}, jobs = [], usedLabels = {};
  values.forEach((v, i) => {
    const row = startRow + i;
    let key = String(v[0]).trim();
    if (!key) return;
    seenSheet[key] = (seenSheet[key] || 0) + 1;
    let list = byLabel[key];
    if (!list && /^\d{1,3}$/.test(key)) {          // 숫자로 바뀌며 앞자리 0이 사라진 경우
      const padded = ('0000' + key).slice(-4);
      if (byLabel[padded]) { list = byLabel[padded]; report.padded.push(key + ' → ' + padded); key = padded; }
    }
    if (!list) { report.noThumb.push('행 ' + row + ': ' + key); return; }
    if (list.length > 1) { report.dupThumb.push(key); return; }          // 썸네일 쪽에 같은 번호가 여러 개
    if (seenSheet[key] > 1) { report.dupSheet.push('행 ' + row + ': ' + key); return; } // 시트 쪽 중복
    usedLabels[key] = true;
    jobs.push({ row: row, entry: list[0] });
  });
  // 중복이 확인되면 앞서 넣기로 한 같은 키의 작업도 뺀다(어느 쪽인지 모르므로 자동으로 넣지 않는다)
  const dupKeys = {};
  report.dupSheet.forEach(t => { dupKeys[t.split(': ')[1]] = true; });
  return jobs.filter(j => !dupKeys[j.entry.label]);
}

function jobsByOrder_(manifest, startRow, report) {
  return manifest.map((e, i) => ({ row: startRow + i, entry: e }));
}

// ---- 도우미 ----
function readManifest_(folder) {
  const it = folder.getFilesByName('manifest.csv');
  if (!it.hasNext()) throw new Error('폴더에 manifest.csv가 없습니다. ShotList Generator가 만든 thumbs 폴더를 올렸는지 확인하세요.');
  let text = it.next().getBlob().getDataAsString('UTF-8').replace(/^\ufeff/, '');
  const rows = Utilities.parseCsv(text);
  const head = rows[0];
  const idx = name => head.indexOf(name);
  return rows.slice(1).filter(r => r.length > 1).map(r => ({
    order: Number(r[idx('order')]), filename: r[idx('filename')], label: r[idx('label')],
    start: Number(r[idx('start_frame')]), length: Number(r[idx('length')]), review: r[idx('review')],
  }));
}

function removeOurs_(sheet, row, col) {
  let removed = false;
  sheet.getImages().forEach(img => {
    const c = img.getAnchorCell();
    if (c.getRow() === row && c.getColumn() === col && (img.getAltTextTitle() || '').indexOf(TAG) === 0) { img.remove(); removed = true; }
  });
  return removed;
}

function fit_(sheet, image, col, row) {
  const w = sheet.getColumnWidth(col) - 8, h = sheet.getRowHeight(row) - 8;
  const ratio = image.getInherentWidth() / image.getInherentHeight();
  let width = w, height = Math.round(w / ratio);
  if (height > h) { height = h; width = Math.round(h * ratio); }
  image.setWidth(Math.max(1, width)).setHeight(Math.max(1, height));
}

function folderId_(text) {
  const m = String(text).match(/[-\w]{25,}/);
  if (!m) throw new Error('드라이브 폴더 링크 또는 ID를 입력해 주세요.');
  return m[0];
}

function colIndex_(letters) {
  let n = 0;
  String(letters).trim().toUpperCase().split('').forEach(c => { n = n * 26 + c.charCodeAt(0) - 64; });
  if (n < 1) throw new Error('열 문자를 확인해 주세요: ' + letters);
  return n;
}

function summary_(r, jobCount) {
  const lines = ['넣은 썸네일 ' + r.inserted + '개 (교체 ' + r.replaced + '개)'];
  if (r.failedInCell) lines.push('셀 안 이미지가 안 되어 셀 위 이미지로 ' + r.failedInCell + '개 넣었습니다.');
  if (r.padded.length) lines.push('앞자리 0을 복원해 맞춘 번호 ' + r.padded.length + '개: ' + r.padded.slice(0, 10).join(', '));
  if (r.noThumb.length) lines.push('맞는 썸네일이 없는 행(넣지 않음) ' + r.noThumb.length + '개: ' + r.noThumb.slice(0, 15).join(' / '));
  if (r.dupThumb.length) lines.push('썸네일 쪽에 같은 번호가 여러 개라 넣지 않음: ' + r.dupThumb.join(', '));
  if (r.dupSheet.length) lines.push('시트에 같은 번호가 여러 행이라 넣지 않음: ' + r.dupSheet.slice(0, 15).join(' / '));
  if (r.missingFile.length) lines.push('폴더에 없는 이미지 파일: ' + r.missingFile.slice(0, 10).join(', '));
  return lines.join('\n');
}

const DIALOG_HTML = `<style>
 body{font:13px sans-serif;margin:12px} label{display:block;margin-top:8px;font-weight:bold} input,select{width:100%;box-sizing:border-box;padding:4px}
 .row{display:flex;gap:8px}.row>div{flex:1} button{margin-top:14px;padding:6px 14px} pre{white-space:pre-wrap;background:#f3f3f3;padding:8px}
</style>
<label>썸네일 폴더(드라이브 링크 또는 ID)</label><input id="folder">
<label>짝 맞추는 방법</label><select id="mode"><option value="key">컷 번호 열 값으로 찾아 넣기 (권장)</option><option value="order">순서대로 시작 행부터 아래로</option></select>
<div class="row"><div><label>컷 번호 열</label><input id="keyCol"></div><div><label>시작 행</label><input id="startRow" type="number"></div><div><label>썸네일 열</label><input id="thumbCol"></div></div>
<label>이미지 방식</label><select id="style"><option value="over">셀 위 이미지 (안정적)</option><option value="cell">셀 안 이미지 (칸 크기에 자동 맞춤, 시험 중)</option></select>
<div class="row"><div><label>열 너비(px, 비우면 그대로)</label><input id="colWidth" type="number"></div><div><label>행 높이(px, 비우면 그대로)</label><input id="rowHeight" type="number"></div></div>
<button onclick="go()">넣기</button> <button onclick="google.script.host.close()">닫기</button><pre id="out"></pre>
<script>
 google.script.run.withSuccessHandler(s=>{for(const k in s){const e=document.getElementById(k);if(e)e.value=s[k];}}).getSettings();
 function go(){const s={};['folder','mode','keyCol','startRow','thumbCol','style','colWidth','rowHeight'].forEach(k=>s[k]=document.getElementById(k).value);
  document.getElementById('out').textContent='실행 중…';
  google.script.run.withSuccessHandler(t=>document.getElementById('out').textContent=t).withFailureHandler(e=>document.getElementById('out').textContent='오류: '+e.message).run(s);}
</script>`;
