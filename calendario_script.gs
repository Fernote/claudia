// Claudia: entrega tus reuniones de Google Calendar (solo lectura) a Claudia, con clave secreta.
const CLAVE = 'CAMBIA_ESTA_CLAVE';

function doGet(e) {
  const p = (e && e.parameter) || {};
  if (p.clave !== CLAVE) return responder({ ok: false, error: 'clave incorrecta' });
  const ahora = Date.now();
  const desde = p.desde ? new Date(p.desde) : new Date(ahora - 86400000);
  const hasta = p.hasta ? new Date(p.hasta) : new Date(ahora + 14 * 86400000);
  const eventos = CalendarApp.getDefaultCalendar().getEvents(desde, hasta).map(function (ev) {
    let estado = '';
    try { estado = String(ev.getMyStatus()); } catch (x) {}
    const todo = ev.isAllDayEvent();
    return {
      titulo: ev.getTitle(),
      inicio: todo ? Utilities.formatDate(ev.getAllDayStartDate(), 'America/Santiago', 'yyyy-MM-dd') : ev.getStartTime().toISOString(),
      fin: todo ? Utilities.formatDate(ev.getAllDayEndDate(), 'America/Santiago', 'yyyy-MM-dd') : ev.getEndTime().toISOString(),
      todo_el_dia: todo,
      ubicacion: ev.getLocation() || '',
      descripcion: (ev.getDescription() || '').slice(0, 600),
      estado: estado
    };
  });
  return responder({ ok: true, eventos: eventos });
}

function responder(obj) {
  return ContentService.createTextOutput(JSON.stringify(obj)).setMimeType(ContentService.MimeType.JSON);
}
