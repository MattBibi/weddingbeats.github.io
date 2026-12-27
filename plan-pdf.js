// A private, offline Letter-size score sheet. All measurements are in PDF points.
(() => {
  'use strict';
  const W = 612, H = 792, margin = 38, right = W - margin, width = right - margin;
  const ink = '#191615', red = '#bc1e2c', grey = '#57504d', hair = '#c9c0b9';
  const fallback = '"Noto Sans CJK SC", "Noto Sans CJK JP", "Noto Sans Devanagari", "Noto Sans Arabic"';
  const serif = '"Times New Roman", "Liberation Serif", ' + fallback + ', serif';
  const sans = 'Arial, "Liberation Sans", ' + fallback + ', sans-serif';
  const clean = value => String(value ?? '').replace(/\s+/gu, ' ').trim();
  const pair = value => String(value).padStart(2, '0');
  function formatDate(date) {
    const value = clean(date);
    if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return value;
    const day = new Date(value + 'T12:00:00Z');
    return isNaN(day) ? value : day.toLocaleDateString('en-CA', {
      day:'numeric', month:'long', year:'numeric', timeZone:'UTC'
    });
  }

  function build(plan) {
    // Reuse one 216 dpi canvas. Let the device shape names, accents and non-Latin text.
    const canvas = document.createElement('canvas');
    canvas.width = W * 3;
    canvas.height = H * 3;
    const ctx = canvas.getContext('2d', { alpha:false });
    ctx.scale(3, 3);
    const segmenter = typeof Intl.Segmenter === 'function'
      ? new Intl.Segmenter(undefined, { granularity:'grapheme' }) : null;
    let textLayer;
    function style(size, font = sans, weight = '') {
      ctx.font = weight + ' ' + size + 'px ' + font;
    }
    function wrap(value, space, size, font, weight) {
      style(size, font, weight);
      const lines = [];
      let line = '';
      const fits = str => ctx.measureText(str).width <= space - 2;
      for (const word of clean(value).split(' ')) {
        const next = line ? line + ' ' + word : word;
        if (fits(next)) { line = next; continue; }
        if (line) lines.push(line);
        line = '';
        if (fits(word)) { line = word; continue; }
        const chars = segmenter ? Array.from(segmenter.segment(word), s => s.segment) : Array.from(word);
        for (const ch of chars) {
          if (line && !fits(line + ch)) { lines.push(line); line = ''; }
          line += ch;
        }
      }
      return [...lines, line];
    }
    function print(text, x, y, size, font = sans, weight = '', color = ink, align = 'left') {
      if (!text) return;
      style(size, font, weight);
      const span = ctx.measureText(text).width;
      if (align === 'right') x -= span;
      ctx.fillStyle = color;
      ctx.fillText(text, x, y);
      textLayer.push(searchable(text, x, y, size, span));
    }
    function label(text, x, y, color = grey, align = 'left') {
      if ('letterSpacing' in ctx) ctx.letterSpacing = '1.1px';
      print(text.toUpperCase(), x, y, 7.8, sans, 'bold', color, align);
      if ('letterSpacing' in ctx) ctx.letterSpacing = '0px';
    }
    function rule(x1, x2, y, color = hair, thickness = 0.55) {
      ctx.strokeStyle = color;
      ctx.lineWidth = thickness;
      ctx.beginPath(); ctx.moveTo(x1, y); ctx.lineTo(x2, y); ctx.stroke();
    }
    function vinyl() {
      ctx.save();
      ctx.translate(right - 34, 105);
      function circle(radius, color, stroke = 0) {
        ctx.beginPath(); ctx.arc(0, 0, radius, 0, Math.PI * 2);
        if (stroke) { ctx.lineWidth = stroke; ctx.strokeStyle = color; ctx.stroke(); }
        else { ctx.fillStyle = color; ctx.fill(); }
      }
      circle(29.5, ink);
      for (let r = 13; r < 29; r += 2.2) circle(r, '#716763', 0.36);
      circle(10, red); circle(1.6, '#ffffff');
      ctx.beginPath(); ctx.moveTo(-109, 6); ctx.bezierCurveTo(-91,-32, -53,35, -24,0);
      ctx.bezierCurveTo(-12,-16, 6,-39, 29,-23);
      ctx.lineWidth = 1.1; ctx.strokeStyle = '#f23140'; ctx.stroke();
      ctx.translate(29,-23); circle(3, '#f23140');
      ctx.restore();
    }

    const fields = [
      { key:'Couple', x:margin, w:176, value:plan.couple },
      { key:'Wedding date', x:230, w:124, value:formatDate(plan.date) },
      { key:'Venue', x:370, w:204, value:plan.venue }
    ];
    const tastes = [
      { key:'Atmosphere', x:margin + 10, w:205, value:plan.mood },
      { key:'Musical styles', x:271, w:293, value:plan.styles }
    ];
    fields.forEach(f => f.lines = wrap(f.value, f.w, 12, serif));
    tastes.forEach(f => f.lines = wrap(f.value, f.w, 10));
    const stripY = 162 + 14 * Math.max(...fields.map(f => f.lines.length));
    const stripH = 28 + 13 * Math.max(...tastes.map(f => f.lines.length));
    const top = stripY + stripH + 30;
    function summary() {
      print('Your music plan.', margin, 117, 42, serif, 'italic');
      vinyl();
      for (const f of fields) {
        label(f.key, f.x, 146);
        f.lines.forEach((s, i) => print(s, f.x, 163 + i * 14, 12, serif));
        if (!f.lines[0]) rule(f.x, f.x + f.w, 166);
      }
      ctx.fillStyle = '#f5f0eb'; ctx.fillRect(margin, stripY, width, stripH);
      for (const f of tastes) {
        label(f.key, f.x, stripY + 14, red);
        f.lines.forEach((s, i) => print(s, f.x, stripY + 30 + i * 13, 10));
        if (!f.lines[0]) rule(f.x, f.x + f.w, stripY + 32);
      }
    }

    const rows = (plan.moments || []).map((moment, i) => {
      const title = wrap(moment.title, 129, 11.6, serif);
      const song = wrap(moment.song, 186, 10);
      const note = wrap(moment.note, 168, 10);
      return { number:pair(i + 1), title, song, note,
        h:15 + 13 * Math.max(title.length, song.length, note.length) };
    });
    const noteText = String(plan.notes || '').trim();
    const paragraphs = noteText.split(/\s*\n\s*/u).flatMap(p => wrap(p, width, 10.5));
    // Reflow line-heavy pasted text to avoid pages of single-word notes.
    const notes = paragraphs.length > 18 ? wrap(noteText, width, 10.5) : paragraphs;
    const blocks = [...rows, { notes, h:29 + Math.max(2, notes.length) * 15 }];
    const pages = [];
    const bottom = 716, continued = 98;
    let left = blocks.reduce((sum, item) => sum + item.h, 0);
    while (blocks.length) {
      const capacity = bottom - (pages.length ? continued : top);
      const count = 1 + Math.ceil(Math.max(0, left - capacity) / (bottom - continued));
      const target = capacity - (capacity + (count - 1) * (bottom - continued) - left) / count;
      const page = [];
      let used = 0;
      while (blocks.length) {
        const next = blocks[0];
        if (page.length && (used + next.h > capacity ||
          (count > 1 && used + next.h / 2 > target && left <= (count - 1) * (bottom - continued)))) break;
        used += next.h;
        left -= next.h;
        page.push(blocks.shift());
      }
      const gap = Math.min(34, Math.max(0, (capacity - used) / page.length));
      pages.push({ page, gap });
    }

    const images = pages.map(({page, gap}, p) => {
      textLayer = [];
      ctx.fillStyle = '#fffefc'; ctx.fillRect(0, 0, W, H);
      print('Wedding Beats', margin, 53, 23, serif, 'italic');
      label('Vancouver   /   ' + pair(p + 1) + ' of ' + pair(pages.length), right, 50, ink, 'right');
      rule(margin, right, 64, red, 1);
      if (!p) summary();
      let y = p ? continued : top;
      if (page[0].title) {
        label('Moment', 63, y - 8);
        label('Song or artist', 205, y - 8);
        label('Cue or note', 406, y - 8);
        rule(margin, right, y, ink, 0.8);
      }
      for (const item of page) {
        const height = item.h + gap;
        if (item.notes) {
          label('Notes for the DJ', margin, y + 17, red);
          item.notes.forEach((s, i) => print(s, margin, y + 35 + i * 15, 10.5));
          const start = y + 39 + (item.notes[0] ? item.notes.length * 15 : 0);
          for (let line = start; line < bottom; line += 19) rule(margin, right, line);
        } else {
          const base = y + 18 + gap / 2;
          print(item.number, margin, base, 10.5, serif, 'italic', red);
          item.title.forEach((s, i) => print(s, 63, base + i * 13, 11.6, serif));
          item.song.forEach((s, i) => print(s, 205, base + i * 13, 10));
          item.note.forEach((s, i) => print(s, 406, base + i * 13, 10, sans, '', grey));
          rule(margin, right, y + height);
        }
        y += height;
      }
      rule(margin, right, 728, ink, 0.8);
      print('Let us take care of the music.', margin, 750, 13.5, serif, 'italic');
      print('weddingbeats.ca/#enquire', right, 749, 9.5, sans, '', red, 'right');
      const data = canvas.toDataURL('image/jpeg', 0.94);
      if (!data.startsWith('data:image/jpeg;')) throw Error('JPEG export unavailable');
      const bytes = atob(data.split(',')[1]);
      const image = new Uint8Array(bytes.length);
      for (let i = 0; i < bytes.length; i++) image[i] = bytes.charCodeAt(i);
      return { image, text:textLayer.join('') };
    });
    canvas.width = canvas.height = 1;
    return pdf(images);
  }

  // A selectable text layer beneath the artwork. Encode user text only as hex.
  function searchable(value, x, y, size, span) {
    let utf16 = 'FEFF', ascii = '';
    for (let i = 0; i < value.length; i++) {
      const code = value.charCodeAt(i);
      utf16 += code.toString(16).padStart(4, '0');
      ascii += code >= 32 && code <= 126 ? code.toString(16) : '3F';
    }
    const scale = (100 * span / (0.6 * size * value.length)).toFixed(3);
    return '/Span << /ActualText <' + utf16 + '> >> BDC\n' +
      'BT /F ' + size + ' Tf 3 Tr ' + scale + ' Tz ' + x.toFixed(2) + ' ' +
      (H - y).toFixed(2) + ' Td <' + ascii + '> Tj ET\nEMC\n';
  }

  // A small PDF 1.4 writer. Outside the JPEG streams every byte is ASCII.
  function pdf(pages) {
    const chunks = [], offsets = [0];
    let length = 0;
    const write = value => { chunks.push(value); length += value.length; };
    function object(body, stream) {
      offsets.push(length);
      write((offsets.length - 1) + ' 0 obj\n<< ' + body);
      if (stream) {
        write(' /Length ' + stream.length + ' >>\nstream\n');
        write(stream);
        write('\nendstream\n');
      } else write(' >>\n');
      write('endobj\n');
    }
    write('%PDF-1.4\n');
    object('/Type /Catalog /Pages 2 0 R /Lang (en-CA)');
    object('/Type /Pages /Count ' + pages.length + ' /Kids [' +
      pages.map((_, i) => (5 + i * 3) + ' 0 R').join(' ') + ']');
    object('/Type /Font /Subtype /Type1 /BaseFont /Courier');
    object('/Title (Your music plan) /Author (Wedding Beats)');
    pages.forEach(({image, text}, i) => {
      const id = 5 + i * 3;
      object('/Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] ' +
        '/Contents ' + (id + 1) + ' 0 R /Resources << /Font << /F 3 0 R >> ' +
        '/XObject << /Sheet ' + (id + 2) + ' 0 R >> >> ' +
        '/Annots [<< /Type /Annot /Subtype /Link /Rect [444 33 576 59] /Border [0 0 0] ' +
        '/A << /S /URI /URI (https://weddingbeats.ca/#enquire) >> >>]');
      object('', 'q 612 0 0 792 0 0 cm /Sheet Do Q\n' + text);
      object('/Type /XObject /Subtype /Image /Width 1836 /Height 2376 ' +
        '/ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode', image);
    });
    const start = length;
    write('xref\n0 ' + offsets.length + '\n0000000000 65535 f \n');
    for (const pos of offsets.slice(1)) write(String(pos).padStart(10, '0') + ' 00000 n \n');
    write('trailer\n<< /Size ' + offsets.length + ' /Root 1 0 R /Info 4 0 R >>\nstartxref\n' +
      start + '\n%%EOF\n');
    return new Blob(chunks, { type:'application/pdf' });
  }
  function download(plan) {
    const link = document.createElement('a');
    link.href = URL.createObjectURL(build(plan));
    link.download = 'Wedding-Beats-Music-Plan.pdf';
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(link.href), 60000);
  }
  window.WeddingPlanPDF = { build, download };
})();
