// ============================================================================
//  SCS-ESP32 — elenco dei dispositivi (fissi da config.h + imparati dal bus)
//  Tutto gira nel loop principale: nessuna protezione tra task necessaria.
// ============================================================================
#include "devices.h"
#include <Preferences.h>
#include <string.h>
#include <strings.h>

#define DEV_TOTAL_MAX (DEVICES_COUNT + DEV_LEARN_MAX)

// record salvato in NVS (namespace "scsdev", chiave "d")
struct LearnedRec {
  uint8_t A, PL, type, flags;      // flags bit0 = tipo scelto a mano
  char    name[DEV_NAME_LEN];
};

static DevEntry s_dev[DEV_TOTAL_MAX];   // prima i fissi (config.h), poi gli imparati
static uint8_t  s_n = 0;
static uint8_t  s_seen[256];            // avvistamenti per indirizzo, prima di impararlo
static bool     s_learn = SCS_LEARN_DEFAULT;
static bool     s_fullWarned = false;

static uint8_t addrIdx(uint8_t A, uint8_t PL) { return (uint8_t)(((A & 0x0F) << 4) | (PL & 0x0F)); }

// Nome "pulito": niente virgolette, barre, < > & e caratteri di controllo (finisce
// in JSON per Home Assistant e nella pagina web); UTF-8 valido, max 23 byte.
static bool sanitizeName(char* dst, const char* src) {
  size_t n = 0;
  while (*src == ' ' || *src == '\t') src++;
  const uint8_t* s = (const uint8_t*)src;
  while (*s) {
    uint8_t c = *s;
    size_t len = (c < 0x80) ? 1 : ((c & 0xE0) == 0xC0) ? 2 : ((c & 0xF0) == 0xE0) ? 3 : ((c & 0xF8) == 0xF0) ? 4 : 0;
    if (len == 0) { s++; continue; }                       // byte non valido: salta
    bool ok = true;
    for (size_t k = 1; k < len; k++) if ((s[k] & 0xC0) != 0x80) { ok = false; break; }
    if (!ok) { s++; continue; }
    if (len == 1 && (c < 0x20 || c == 0x7F || c == '"' || c == '\\' || c == '<' || c == '>' || c == '&')) { s++; continue; }
    if (n + len > DEV_NAME_LEN - 1) break;                  // non spezza un carattere a meta'
    memcpy(dst + n, s, len);
    n += len; s += len;
  }
  while (n > 0 && dst[n - 1] == ' ') n--;
  dst[n] = 0;
  return n > 0;
}

static void defaultName(char* dst, uint8_t A, uint8_t PL) {
  snprintf(dst, DEV_NAME_LEN, "SCS %u.%u", (unsigned)A, (unsigned)PL);
}

static void saveLearned() {
  static LearnedRec buf[DEV_LEARN_MAX];
  uint8_t n = 0;
  for (uint8_t i = 0; i < s_n; i++) {
    if (!s_dev[i].learned) continue;
    LearnedRec& r = buf[n++];
    memset(&r, 0, sizeof(r));
    r.A = s_dev[i].A; r.PL = s_dev[i].PL; r.type = s_dev[i].type;
    r.flags = s_dev[i].manualType ? 1 : 0;
    strlcpy(r.name, s_dev[i].name, sizeof(r.name));
  }
  Preferences p;
  if (!p.begin("scsdev", false)) { Serial.println(F("[DEV] ERRORE: NVS non disponibile")); return; }
  p.putUChar("v", 1);
  p.putUChar("n", n);
  if (n) p.putBytes("d", buf, n * sizeof(LearnedRec));
  else   p.remove("d");
  p.end();
}

void devBegin() {
  s_n = 0;
  memset(s_seen, 0, sizeof(s_seen));
  for (size_t i = 0; i < DEVICES_COUNT && s_n < DEV_TOTAL_MAX; i++) {
    DevEntry& d = s_dev[s_n++];
    d.A = DEVICES[i].A; d.PL = DEVICES[i].PL;
    d.type = DEVICES[i].type <= DEV_TAPPARELLA ? DEVICES[i].type : DEV_LUCE;
    d.learned = false; d.manualType = true;
    if (!sanitizeName(d.name, DEVICES[i].name)) defaultName(d.name, d.A, d.PL);
  }
  Preferences p;
  if (p.begin("scsdev", true)) {               // alla prima accensione il namespace non c'e'
    s_learn = p.getBool("learn", SCS_LEARN_DEFAULT);
    uint8_t n = p.getUChar("n", 0);
    if (p.getUChar("v", 0) == 1 && n > 0 && n <= DEV_LEARN_MAX) {
      static LearnedRec buf[DEV_LEARN_MAX];
      size_t got = p.getBytes("d", buf, n * sizeof(LearnedRec));
      if (got == n * sizeof(LearnedRec)) {
        for (uint8_t k = 0; k < n && s_n < DEV_TOTAL_MAX; k++) {
          const LearnedRec& r = buf[k];
          if (r.A > 10 || r.PL > 15 || (r.A == 0 && r.PL == 0) || r.type > DEV_TAPPARELLA) continue;
          if (devFind(r.A, r.PL) >= 0) continue;           // gia' in config.h: vince quello
          DevEntry& d = s_dev[s_n++];
          d.A = r.A; d.PL = r.PL; d.type = r.type;
          d.learned = true; d.manualType = (r.flags & 1) != 0;
          char tmp[DEV_NAME_LEN + 1];
          memcpy(tmp, r.name, DEV_NAME_LEN); tmp[DEV_NAME_LEN] = 0;
          if (!sanitizeName(d.name, tmp)) defaultName(d.name, d.A, d.PL);
        }
      }
    }
    p.end();
  }
}

uint8_t devCount() { return s_n; }

const DevEntry* devAt(uint8_t i) { return i < s_n ? &s_dev[i] : nullptr; }

int devFind(uint8_t A, uint8_t PL) {
  for (uint8_t i = 0; i < s_n; i++)
    if (s_dev[i].A == A && s_dev[i].PL == PL) return i;
  return -1;
}

int devFindByName(const char* name) {
  if (!name || !*name) return -1;
  for (uint8_t i = 0; i < s_n; i++)
    if (!strcasecmp(s_dev[i].name, name)) return i;
  return -1;
}

const char* devNameOf(uint8_t A, uint8_t PL) {
  int i = devFind(A, PL);
  return i >= 0 ? s_dev[i].name : nullptr;
}

const char* devTypeName(uint8_t type) {
  return type == DEV_DIMMER ? "dimmer" : type == DEV_TAPPARELLA ? "tapparella" : "luce";
}

int devParseType(const char* s) {
  if (!s) return -1;
  if (!strcasecmp(s, "luce") || !strcasecmp(s, "light") || !strcasecmp(s, "rele")) return DEV_LUCE;
  if (!strcasecmp(s, "dimmer")) return DEV_DIMMER;
  if (!strcasecmp(s, "tapparella") || !strcasecmp(s, "serranda") || !strcasecmp(s, "cover")) return DEV_TAPPARELLA;
  return -1;
}

// tipo suggerito dal codice di stato di una trama (vedi docs/02 §4)
static int typeFromState(uint8_t s) {
  if (s == 0x00 || s == 0x01) return DEV_LUCE;
  if ((s & 0x0F) == 0x0D && (s >> 4) <= 9) return DEV_DIMMER;
  if (s == 0x08 || s == 0x09 || s == 0x0A) return DEV_TAPPARELLA;
  return -1;
}

int devObserve(uint8_t A, uint8_t PL, uint8_t stato, uint8_t weight, int* idx) {
  if (idx) *idx = -1;
  if (A > 10 || PL > 15 || (A == 0 && PL == 0)) return DEV_OBS_NONE;
  const int t = typeFromState(stato);
  if (t < 0) return DEV_OBS_NONE;

  int i = devFind(A, PL);
  if (i >= 0) {
    if (idx) *idx = i;
    DevEntry& d = s_dev[i];
    // una luce imparata da ON/OFF diventa dimmer o tapparella appena si vedono i codici giusti
    if (d.learned && !d.manualType && d.type == DEV_LUCE && t != DEV_LUCE) {
      d.type = (uint8_t)t;
      saveLearned();
      return DEV_OBS_TYPE;
    }
    return DEV_OBS_NONE;
  }
  if (!s_learn) return DEV_OBS_NONE;

  // serve una conferma: comando del pulsante + stato dell'attuatore (o due pressioni);
  // cosi' una trama sporca con checksum buono per caso non crea dispositivi fantasma
  uint8_t& seen = s_seen[addrIdx(A, PL)];
  seen = (uint8_t)((seen + weight > 250) ? 250 : seen + weight);
  if (seen < 2) return DEV_OBS_NONE;

  if (devLearnedCount() >= DEV_LEARN_MAX || s_n >= DEV_TOTAL_MAX) {
    if (!s_fullWarned) {
      Serial.printf("[DEV] elenco pieno (%u imparati): %u.%u non aggiunto ('forget' per liberare posti)\n",
                    (unsigned)DEV_LEARN_MAX, (unsigned)A, (unsigned)PL);
      s_fullWarned = true;
    }
    return DEV_OBS_NONE;
  }
  DevEntry& d = s_dev[s_n];
  d.A = A; d.PL = PL; d.type = (uint8_t)t;
  d.learned = true; d.manualType = false;
  defaultName(d.name, A, PL);
  if (idx) *idx = s_n;
  s_n++;
  saveLearned();
  return DEV_OBS_NEW;
}

int devImport(uint8_t A, uint8_t PL, uint8_t type, const char* name) {
  if (A > 10 || PL > 15 || (A == 0 && PL == 0) || type > DEV_TAPPARELLA) return DEV_IMP_NONE;
  char def[DEV_NAME_LEN], nm[DEV_NAME_LEN];
  defaultName(def, A, PL);
  if (!name || !sanitizeName(nm, name)) strlcpy(nm, def, sizeof(nm));

  int i = devFind(A, PL);
  if (i >= 0) {
    DevEntry& d = s_dev[i];
    if (!d.learned) return DEV_IMP_NONE;                       // scritto in config.h: vince quello
    bool changed = false;
    if (!strcmp(d.name, def) && strcmp(nm, def) != 0) {        // ha ancora il nome automatico
      int other = devFindByName(nm);
      if (other < 0 || other == i) { strlcpy(d.name, nm, DEV_NAME_LEN); changed = true; }
    }
    if (!d.manualType && d.type == DEV_LUCE && type != DEV_LUCE) { d.type = type; changed = true; }
    return changed ? DEV_IMP_UPDATED : DEV_IMP_NONE;
  }
  if (devLearnedCount() >= DEV_LEARN_MAX || s_n >= DEV_TOTAL_MAX) return DEV_IMP_NONE;
  if (devFindByName(nm) >= 0) strlcpy(nm, def, sizeof(nm));      // nomi unici
  DevEntry& d = s_dev[s_n++];
  d.A = A; d.PL = PL; d.type = type;
  d.learned = true; d.manualType = false;
  strlcpy(d.name, nm, DEV_NAME_LEN);
  return DEV_IMP_ADDED;
}

void devSave() { saveLearned(); }

bool devRename(int i, const char* name) {
  if (i < 0 || i >= s_n || !s_dev[i].learned) return false;
  char tmp[DEV_NAME_LEN];
  if (!sanitizeName(tmp, name)) return false;
  int other = devFindByName(tmp);
  if (other >= 0 && other != i) return false;             // nomi unici (servono al Bluetooth)
  strlcpy(s_dev[i].name, tmp, DEV_NAME_LEN);
  saveLearned();
  return true;
}

bool devSetType(int i, uint8_t type) {
  if (i < 0 || i >= s_n || !s_dev[i].learned || type > DEV_TAPPARELLA) return false;
  s_dev[i].type = type;
  s_dev[i].manualType = true;
  saveLearned();
  return true;
}

bool devForget(int i) {
  if (i < 0 || i >= s_n || !s_dev[i].learned) return false;
  s_seen[addrIdx(s_dev[i].A, s_dev[i].PL)] = 0;           // si re-impara alla prossima pressione
  for (int k = i; k < s_n - 1; k++) s_dev[k] = s_dev[k + 1];
  s_n--;
  s_fullWarned = false;
  saveLearned();
  return true;
}

uint8_t devForgetAll() {
  uint8_t removed = 0, w = 0;
  for (uint8_t i = 0; i < s_n; i++) {
    if (s_dev[i].learned) { removed++; continue; }
    s_dev[w++] = s_dev[i];
  }
  s_n = w;
  memset(s_seen, 0, sizeof(s_seen));
  s_fullWarned = false;
  saveLearned();
  return removed;
}

uint8_t devLearnedCount() {
  uint8_t n = 0;
  for (uint8_t i = 0; i < s_n; i++) if (s_dev[i].learned) n++;
  return n;
}

void devSetLearning(bool on) {
  s_learn = on;
  Preferences p;
  if (p.begin("scsdev", false)) { p.putBool("learn", on); p.end(); }
}

bool devLearning() { return s_learn; }
