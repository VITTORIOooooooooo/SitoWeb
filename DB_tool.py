"""
DB_tool.py
Modulo che contiene TUTTE le funzioni di accesso al database MySQL.
main.py non scrive mai SQL: chiama solo le funzioni di questo file.

PROTEZIONE DA SQL INJECTION
Ogni valore che arriva dall'utente viene passato a cursor.execute() come
PARAMETRO (i segnaposto %s), mai concatenato dentro la stringa SQL.
È PyMySQL a fare l'escape dei caratteri pericolosi (', ", ;, --, ...).
Dove non si possono usare i parametri (il nome della colonna in ORDER BY)
usiamo una "lista bianca" di valori ammessi.
"""
from datetime import date, datetime
from decimal import Decimal

import pymysql
import pymysql.cursors

import config

TABELLE = ["profili", "righe_ordine", "ordini", "carrello", "log_attivita", "messaggi", "prodotti", "utenti"]


# =====================================================================
#  CONNESSIONE E FUNZIONI DI SUPPORTO
# =====================================================================

def get_connection():
    """Apre una connessione al database MySQL usando i dati del file .env."""
    return pymysql.connect(
        host=config.DB_HOST,
        port=config.DB_PORT,
        user=config.DB_USER,
        password=config.DB_PASSWORD,
        database=config.DB_NAME,
        charset="utf8mb4",
        cursorclass=pymysql.cursors.DictCursor,  # ogni riga arriva come dizionario
        connect_timeout=5,
    )


def _pulisci(riga):
    """Converte Decimal e date in tipi che si possono mandare in JSON."""
    if riga is None:
        return None
    for chiave, valore in riga.items():
        if isinstance(valore, Decimal):
            riga[chiave] = float(valore)
        elif isinstance(valore, datetime):
            riga[chiave] = valore.strftime("%Y-%m-%d %H:%M")
        elif isinstance(valore, date):
            riga[chiave] = valore.isoformat()
    return riga


def leggi(query, parametri=(), uno=False):
    """Esegue una SELECT e restituisce una lista di righe (o una sola riga se uno=True)."""
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(query, parametri)
            if uno:
                return cursor.fetchone()
            return cursor.fetchall()
    finally:
        conn.close()


def scrivi(query, parametri=()):
    """Esegue INSERT / UPDATE / DELETE, salva (commit) e restituisce l'id inserito o le righe toccate."""
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            righe = cursor.execute(query, parametri)
            conn.commit()
            return cursor.lastrowid if query.lstrip().upper().startswith("INSERT") else righe
    finally:
        conn.close()


# =====================================================================
#  CREAZIONE DEL DATABASE E DELLE TABELLE
# =====================================================================

def crea_database_se_manca():
    """Utile in locale (XAMPP): crea il database se non esiste. A scuola di solito esiste già."""
    conn = pymysql.connect(host=config.DB_HOST, port=config.DB_PORT, user=config.DB_USER,
                           password=config.DB_PASSWORD, charset="utf8mb4", connect_timeout=5)
    try:
        with conn.cursor() as cursor:
            # il nome del database non può essere un parametro %s: lo "quotiamo" con i backtick
            nome = config.DB_NAME.replace("`", "")
            cursor.execute(f"CREATE DATABASE IF NOT EXISTS `{nome}` CHARACTER SET utf8mb4")
        conn.commit()
    finally:
        conn.close()


def crea_tabelle():
    """Crea le tabelle del progetto (se non esistono già)."""
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS utenti (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    username VARCHAR(30) NOT NULL UNIQUE,
                    email VARCHAR(120) NOT NULL UNIQUE,
                    password_hash VARCHAR(255) NOT NULL,
                    ruolo ENUM('base', 'gestore') NOT NULL DEFAULT 'base',
                    attivo TINYINT(1) NOT NULL DEFAULT 0,
                    token_conferma CHAR(64) NULL,
                    scadenza_conferma DATETIME NULL,
                    token_reset CHAR(64) NULL,
                    scadenza_reset DATETIME NULL,
                    ultimo_accesso DATETIME NULL,
                    creato_il DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
            """)
            # Relazione 1:1 con utenti: utente_id è sia PRIMARY KEY sia FOREIGN KEY
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS profili (
                    utente_id INT PRIMARY KEY,
                    telefono VARCHAR(20) NOT NULL DEFAULT '',
                    indirizzo VARCHAR(150) NOT NULL DEFAULT '',
                    citta VARCHAR(60) NOT NULL DEFAULT '',
                    cap VARCHAR(10) NOT NULL DEFAULT '',
                    FOREIGN KEY (utente_id) REFERENCES utenti(id) ON DELETE CASCADE
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS prodotti (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    nome VARCHAR(100) NOT NULL,
                    categoria VARCHAR(50) NOT NULL,
                    referente VARCHAR(100) NOT NULL,
                    descrizione TEXT NULL,
                    prezzo DECIMAL(10, 2) NOT NULL,
                    quantita INT NOT NULL DEFAULT 0,
                    disponibilita VARCHAR(20) NOT NULL,
                    data_uscita DATE NOT NULL,
                    data_produzione DATE NOT NULL,
                    immagine MEDIUMBLOB NULL,
                    immagine_tipo VARCHAR(30) NULL,
                    creato_il DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    modificato_il DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS log_attivita (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    utente_id INT NULL,
                    username VARCHAR(30) NOT NULL,
                    azione VARCHAR(30) NOT NULL,
                    dettaglio VARCHAR(255) NOT NULL,
                    creato_il DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (utente_id) REFERENCES utenti(id) ON DELETE SET NULL
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS messaggi (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    nome VARCHAR(80) NOT NULL,
                    email VARCHAR(120) NOT NULL,
                    testo TEXT NOT NULL,
                    creato_il DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
            """)
            # Carrello: una riga per ogni prodotto nel carrello di un utente.
            # La chiave primaria doppia (utente_id, prodotto_id) impedisce i doppioni.
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS carrello (
                    utente_id INT NOT NULL,
                    prodotto_id INT NOT NULL,
                    quantita INT NOT NULL,
                    aggiunto_il DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (utente_id, prodotto_id),
                    FOREIGN KEY (utente_id) REFERENCES utenti(id) ON DELETE CASCADE,
                    FOREIGN KEY (prodotto_id) REFERENCES prodotti(id) ON DELETE CASCADE
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS ordini (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    utente_id INT NULL,
                    username VARCHAR(30) NOT NULL,
                    subtotale DECIMAL(10, 2) NOT NULL,
                    spedizione DECIMAL(10, 2) NOT NULL,
                    totale DECIMAL(10, 2) NOT NULL,
                    creato_il DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (utente_id) REFERENCES utenti(id) ON DELETE SET NULL
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
            """)
            # Nelle righe dell'ordine copio nome e prezzo: se poi il prodotto cambia
            # o viene eliminato, l'ordine resta uguale a com'era al momento dell'acquisto.
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS righe_ordine (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    ordine_id INT NOT NULL,
                    prodotto_id INT NULL,
                    nome_prodotto VARCHAR(100) NOT NULL,
                    prezzo_unitario DECIMAL(10, 2) NOT NULL,
                    quantita INT NOT NULL,
                    FOREIGN KEY (ordine_id) REFERENCES ordini(id) ON DELETE CASCADE,
                    FOREIGN KEY (prodotto_id) REFERENCES prodotti(id) ON DELETE SET NULL
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
            """)
        conn.commit()
    finally:
        conn.close()


def elimina_tabelle():
    """Cancella tutte le tabelle del progetto (usata solo da init_db.py per ripartire da zero)."""
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            # disattivo per un attimo i controlli sulle FOREIGN KEY, così l'ordine delle DROP non conta
            cursor.execute("SET FOREIGN_KEY_CHECKS = 0")
            for tabella in TABELLE:
                cursor.execute(f"DROP TABLE IF EXISTS {tabella}")
            cursor.execute("SET FOREIGN_KEY_CHECKS = 1")
        conn.commit()
    finally:
        conn.close()


def verifica_struttura():
    """
    Controlla che il database sia pronto (tabelle create con le colonne giuste).
    Restituisce None se è tutto a posto, altrimenti un messaggio d'errore.
    """
    try:
        righe = leggi(
            "SELECT TABLE_NAME, COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA = %s",
            (config.DB_NAME,),
        )
    except pymysql.MySQLError as errore:
        return f"Impossibile collegarsi al database: {errore}"

    colonne = {(r["TABLE_NAME"].lower(), r["COLUMN_NAME"].lower()) for r in righe}
    necessarie = [("utenti", "password_hash"), ("prodotti", "immagine"), ("prodotti", "categoria"),
                  ("log_attivita", "azione"), ("messaggi", "testo"), ("carrello", "quantita"),
                  ("ordini", "totale"), ("righe_ordine", "prezzo_unitario"), ("profili", "telefono")]
    mancanti = [f"{t}.{c}" for t, c in necessarie if (t, c) not in colonne]
    if mancanti:
        return "Struttura del database mancante o vecchia (" + ", ".join(mancanti) + ")."
    return None


# =====================================================================
#  UTENTI E PROFILO (1:1)
# =====================================================================

CAMPI_UTENTE = "id, username, email, ruolo, attivo, ultimo_accesso, creato_il"


def crea_utente(username, email, password_hash, ruolo="base", attivo=False,
                token_conferma=None, scadenza_conferma=None):
    return scrivi(
        """INSERT INTO utenti (username, email, password_hash, ruolo, attivo, token_conferma, scadenza_conferma)
           VALUES (%s, %s, %s, %s, %s, %s, %s)""",
        (username, email.lower(), password_hash, ruolo, int(attivo), token_conferma, scadenza_conferma),
    )


def trova_utente_per_id(utente_id):
    return _pulisci(leggi(f"SELECT {CAMPI_UTENTE} FROM utenti WHERE id = %s", (utente_id,), uno=True))


def trova_utente_per_login(username_o_email):
    """Usata nel login: restituisce anche l'hash della password per poterlo verificare."""
    return leggi(
        "SELECT * FROM utenti WHERE username = %s OR email = %s",
        (username_o_email, username_o_email.lower()),
        uno=True,
    )


def trova_utente_per_email(email):
    return leggi("SELECT * FROM utenti WHERE email = %s", (email.lower(),), uno=True)


def esiste_username(username):
    return leggi("SELECT id FROM utenti WHERE username = %s", (username,), uno=True) is not None


def esiste_email(email):
    return leggi("SELECT id FROM utenti WHERE email = %s", (email.lower(),), uno=True) is not None


def trova_utente_per_token_conferma(token_hash):
    return leggi("SELECT * FROM utenti WHERE token_conferma = %s", (token_hash,), uno=True)


def attiva_utente(utente_id):
    """Attiva l'account e cancella il token di conferma (così il link non si può riusare)."""
    scrivi("UPDATE utenti SET attivo = 1, token_conferma = NULL, scadenza_conferma = NULL WHERE id = %s",
           (utente_id,))


def imposta_token_conferma(utente_id, token_hash, scadenza):
    scrivi("UPDATE utenti SET token_conferma = %s, scadenza_conferma = %s WHERE id = %s",
           (token_hash, scadenza, utente_id))


def imposta_token_reset(utente_id, token_hash, scadenza):
    scrivi("UPDATE utenti SET token_reset = %s, scadenza_reset = %s WHERE id = %s",
           (token_hash, scadenza, utente_id))


def trova_utente_per_token_reset(token_hash):
    return leggi("SELECT * FROM utenti WHERE token_reset = %s", (token_hash,), uno=True)


def aggiorna_password(utente_id, password_hash):
    scrivi("UPDATE utenti SET password_hash = %s, token_reset = NULL, scadenza_reset = NULL WHERE id = %s",
           (password_hash, utente_id))


def aggiorna_ultimo_accesso(utente_id):
    scrivi("UPDATE utenti SET ultimo_accesso = NOW() WHERE id = %s", (utente_id,))


def elenco_utenti(cerca=None, ruolo=None):
    query = f"SELECT {CAMPI_UTENTE} FROM utenti WHERE 1=1"
    parametri = []
    if cerca:
        query += " AND (username LIKE %s OR email LIKE %s)"
        parametri += [f"%{cerca}%", f"%{cerca}%"]
    if ruolo:
        query += " AND ruolo = %s"
        parametri.append(ruolo)
    query += " ORDER BY id"
    return [_pulisci(r) for r in leggi(query, parametri)]


def aggiorna_utente(utente_id, ruolo, attivo):
    return scrivi("UPDATE utenti SET ruolo = %s, attivo = %s WHERE id = %s", (ruolo, int(attivo), utente_id))


def elimina_utente(utente_id):
    return scrivi("DELETE FROM utenti WHERE id = %s", (utente_id,))


def recupera_profilo(utente_id):
    """Legge i recapiti (relazione 1:1) o restituisce campi vuoti se non ancora compilati."""
    riga = leggi("SELECT * FROM profili WHERE utente_id = %s", (utente_id,), uno=True)
    return riga or {"telefono": "", "indirizzo": "", "citta": "", "cap": ""}


def salva_profilo(utente_id, telefono, indirizzo, citta, cap):
    """Inserisce o aggiorna l'unica riga associata all'utente nella tabella profili (1:1)."""
    scrivi("""
        INSERT INTO profili (utente_id, telefono, indirizzo, citta, cap)
        VALUES (%s, %s, %s, %s, %s)
        ON DUPLICATE KEY UPDATE
            telefono = VALUES(telefono),
            indirizzo = VALUES(indirizzo),
            citta = VALUES(citta),
            cap = VALUES(cap)
    """, (utente_id, telefono, indirizzo, citta, cap))


# =====================================================================
#  PRODOTTI
# =====================================================================

# Colonne restituite nelle liste: l'immagine NON viene letta (sarebbe pesante),
# diciamo solo se c'è con "ha_immagine".
CAMPI_PRODOTTO = """id, nome, categoria, referente, descrizione, prezzo, quantita, disponibilita,
                    data_uscita, data_produzione, creato_il, modificato_il,
                    (immagine IS NOT NULL) AS ha_immagine"""

# Lista bianca per ORDER BY: i nomi delle colonne non possono essere passati come
# parametri %s, quindi accettiamo SOLO questi valori.
COLONNE_ORDINABILI = {"id", "nome", "categoria", "referente", "prezzo", "quantita",
                      "disponibilita", "data_uscita", "data_produzione", "modificato_il"}

DISPONIBILITA = ["Disponibile", "In arrivo", "Esaurito"]


def recupera_prodotti(cerca=None, categoria=None, disponibilita=None,
                      prezzo_min=None, prezzo_max=None, uscita_da=None, uscita_a=None,
                      ordina="id", direzione="asc"):
    """Ricerca, filtri e ordinamento vengono fatti direttamente dal database con la query SQL."""
    query = f"SELECT {CAMPI_PRODOTTO} FROM prodotti WHERE 1=1"
    parametri = []

    if cerca:
        query += """ AND (nome LIKE %s OR referente LIKE %s OR categoria LIKE %s
                          OR descrizione LIKE %s OR CAST(id AS CHAR) = %s)"""
        like = f"%{cerca}%"
        parametri += [like, like, like, like, cerca]
    if categoria:
        query += " AND categoria = %s"
        parametri.append(categoria)
    if disponibilita:
        query += " AND disponibilita = %s"
        parametri.append(disponibilita)
    if prezzo_min is not None:
        query += " AND prezzo >= %s"
        parametri.append(prezzo_min)
    if prezzo_max is not None:
        query += " AND prezzo <= %s"
        parametri.append(prezzo_max)
    if uscita_da:
        query += " AND data_uscita >= %s"
        parametri.append(uscita_da)
    if uscita_a:
        query += " AND data_uscita <= %s"
        parametri.append(uscita_a)

    if ordina not in COLONNE_ORDINABILI:
        ordina = "id"
    direzione = "DESC" if direzione == "desc" else "ASC"
    query += f" ORDER BY {ordina} {direzione}, id ASC"

    prodotti = [_pulisci(r) for r in leggi(query, parametri)]
    for p in prodotti:
        p["ha_immagine"] = bool(p["ha_immagine"])
    return prodotti


def recupera_prodotto(prodotto_id):
    riga = _pulisci(leggi(f"SELECT {CAMPI_PRODOTTO} FROM prodotti WHERE id = %s", (prodotto_id,), uno=True))
    if riga:
        riga["ha_immagine"] = bool(riga["ha_immagine"])
    return riga


def crea_prodotto(dati, immagine=None, immagine_tipo=None):
    return scrivi(
        """INSERT INTO prodotti (nome, categoria, referente, descrizione, prezzo, quantita, disponibilita,
                                 data_uscita, data_produzione, immagine, immagine_tipo)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
        (dati["nome"], dati["categoria"], dati["referente"], dati["descrizione"], dati["prezzo"],
         dati["quantita"], dati["disponibilita"], dati["data_uscita"], dati["data_produzione"],
         immagine, immagine_tipo),
    )


def aggiorna_prodotto(prodotto_id, dati, immagine=None, immagine_tipo=None, rimuovi_immagine=False):
    query = """UPDATE prodotti SET nome = %s, categoria = %s, referente = %s, descrizione = %s,
                      prezzo = %s, quantita = %s, disponibilita = %s, data_uscita = %s, data_produzione = %s"""
    parametri = [dati["nome"], dati["categoria"], dati["referente"], dati["descrizione"], dati["prezzo"],
                 dati["quantita"], dati["disponibilita"], dati["data_uscita"], dati["data_produzione"]]
    if immagine is not None:            # nuova immagine caricata
        query += ", immagine = %s, immagine_tipo = %s"
        parametri += [immagine, immagine_tipo]
    elif rimuovi_immagine:              # l'utente ha chiesto di toglierla
        query += ", immagine = NULL, immagine_tipo = NULL"
    query += " WHERE id = %s"
    parametri.append(prodotto_id)
    return scrivi(query, parametri)


def elimina_prodotto(prodotto_id):
    return scrivi("DELETE FROM prodotti WHERE id = %s", (prodotto_id,))


def recupera_immagine(prodotto_id):
    """Restituisce i byte dell'immagine salvata nel database e il suo tipo (es. image/webp)."""
    return leggi("SELECT immagine, immagine_tipo FROM prodotti WHERE id = %s AND immagine IS NOT NULL",
                 (prodotto_id,), uno=True)


def elenco_categorie():
    return [r["categoria"] for r in leggi("SELECT DISTINCT categoria FROM prodotti ORDER BY categoria")]


def prodotti_in_evidenza(quanti=6):
    """I prodotti disponibili più costosi con immagine: usati nella pagina azienda."""
    righe = leggi(f"""SELECT {CAMPI_PRODOTTO} FROM prodotti
                      WHERE disponibilita = 'Disponibile' AND immagine IS NOT NULL
                      ORDER BY prezzo DESC LIMIT %s""", (quanti,))
    return [_pulisci(r) for r in righe]


def statistiche():
    """Numeri calcolati dal database con funzioni di aggregazione (COUNT, SUM, AVG, GROUP BY)."""
    totali = _pulisci(leggi("""
        SELECT COUNT(*) AS prodotti,
               COALESCE(SUM(quantita), 0) AS pezzi,
               COALESCE(SUM(prezzo * quantita), 0) AS valore_magazzino,
               COALESCE(AVG(prezzo), 0) AS prezzo_medio,
               COUNT(DISTINCT categoria) AS categorie,
               SUM(disponibilita = 'Disponibile') AS disponibili,
               SUM(disponibilita = 'Esaurito') AS esauriti,
               SUM(disponibilita = 'In arrivo') AS in_arrivo
        FROM prodotti""", uno=True))
    per_categoria = [_pulisci(r) for r in leggi("""
        SELECT categoria, COUNT(*) AS numero, SUM(quantita) AS pezzi
        FROM prodotti GROUP BY categoria ORDER BY numero DESC, categoria""")]
    utenti = leggi("SELECT COUNT(*) AS n FROM utenti WHERE attivo = 1", uno=True)["n"]

    # SUM su colonne booleane restituisce Decimal o None: li normalizziamo a int
    for chiave in ("disponibili", "esauriti", "in_arrivo", "pezzi"):
        totali[chiave] = int(totali[chiave] or 0)
    for r in per_categoria:
        r["pezzi"] = int(r["pezzi"] or 0)
    totali["utenti_attivi"] = utenti
    return {"totali": totali, "per_categoria": per_categoria}


# =====================================================================
#  REGISTRO ATTIVITÀ E MESSAGGI
# =====================================================================

def registra_attivita(utente_id, username, azione, dettaglio):
    scrivi("INSERT INTO log_attivita (utente_id, username, azione, dettaglio) VALUES (%s, %s, %s, %s)",
           (utente_id, username, azione, dettaglio[:255]))


def ultime_attivita(quante=50):
    return [_pulisci(r) for r in leggi(
        "SELECT id, username, azione, dettaglio, creato_il FROM log_attivita ORDER BY id DESC LIMIT %s",
        (quante,))]


def salva_messaggio(nome, email, testo):
    return scrivi("INSERT INTO messaggi (nome, email, testo) VALUES (%s, %s, %s)", (nome, email, testo))


def elenco_messaggi():
    return [_pulisci(r) for r in leggi("SELECT * FROM messaggi ORDER BY id DESC")]


def elimina_messaggio(messaggio_id):
    return scrivi("DELETE FROM messaggi WHERE id = %s", (messaggio_id,))


# =====================================================================
#  CARRELLO E ORDINI
# =====================================================================

def carrello_utente(utente_id):
    """Prodotti nel carrello con i dati aggiornati presi dalla tabella prodotti (JOIN)."""
    righe = leggi("""
        SELECT c.prodotto_id, c.quantita, p.nome, p.categoria, p.prezzo,
               p.quantita AS in_magazzino, p.disponibilita, p.modificato_il,
               (p.immagine IS NOT NULL) AS ha_immagine,
               p.prezzo * c.quantita AS subtotale
        FROM carrello c
        JOIN prodotti p ON p.id = c.prodotto_id
        WHERE c.utente_id = %s
        ORDER BY c.aggiunto_il, p.nome""", (utente_id,))
    righe = [_pulisci(r) for r in righe]
    for r in righe:
        r["ha_immagine"] = bool(r["ha_immagine"])
    return righe


def conta_carrello(utente_id):
    """Numero totale di pezzi nel carrello (per il contatore nella barra in alto)."""
    riga = leggi("SELECT COALESCE(SUM(quantita), 0) AS n FROM carrello WHERE utente_id = %s",
                 (utente_id,), uno=True)
    return int(riga["n"])


def quantita_nel_carrello(utente_id, prodotto_id):
    riga = leggi("SELECT quantita FROM carrello WHERE utente_id = %s AND prodotto_id = %s",
                 (utente_id, prodotto_id), uno=True)
    return riga["quantita"] if riga else 0


def aggiungi_al_carrello(utente_id, prodotto_id, quantita):
    """Se il prodotto è già nel carrello ne aumenta la quantità, altrimenti lo inserisce."""
    scrivi("""INSERT INTO carrello (utente_id, prodotto_id, quantita) VALUES (%s, %s, %s)
              ON DUPLICATE KEY UPDATE quantita = quantita + %s""",
           (utente_id, prodotto_id, quantita, quantita))


def imposta_quantita_carrello(utente_id, prodotto_id, quantita):
    return scrivi("UPDATE carrello SET quantita = %s WHERE utente_id = %s AND prodotto_id = %s",
                  (quantita, utente_id, prodotto_id))


def rimuovi_dal_carrello(utente_id, prodotto_id):
    return scrivi("DELETE FROM carrello WHERE utente_id = %s AND prodotto_id = %s", (utente_id, prodotto_id))


def svuota_carrello(utente_id):
    return scrivi("DELETE FROM carrello WHERE utente_id = %s", (utente_id,))


def crea_ordine(utente_id, username, soglia_spedizione_gratis, costo_spedizione):
    """
    Trasforma il carrello in un ordine usando una TRANSAZIONE:
    o vanno a buon fine tutte le operazioni (ordine, righe, magazzino, carrello svuotato)
    oppure nessuna (rollback). SELECT ... FOR UPDATE blocca le righe dei prodotti
    finché la transazione non finisce, così due utenti non comprano lo stesso ultimo pezzo.
    Restituisce l'id dell'ordine; se qualcosa non va solleva ValueError con il motivo.
    """
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            conn.begin()
            cursor.execute("""
                SELECT c.prodotto_id, c.quantita, p.nome, p.prezzo, p.quantita AS in_magazzino, p.disponibilita
                FROM carrello c JOIN prodotti p ON p.id = c.prodotto_id
                WHERE c.utente_id = %s
                FOR UPDATE""", (utente_id,))
            righe = cursor.fetchall()
            if not righe:
                raise ValueError("Il carrello è vuoto.")
            for r in righe:
                if r["disponibilita"] != "Disponibile":
                    raise ValueError(f"«{r['nome']}» non è più disponibile: rimuovilo dal carrello.")
                if r["quantita"] > r["in_magazzino"]:
                    raise ValueError(f"Di «{r['nome']}» sono rimasti solo {r['in_magazzino']} pezzi.")

            subtotale = sum(r["prezzo"] * r["quantita"] for r in righe)
            spedizione = Decimal("0") if subtotale >= soglia_spedizione_gratis else Decimal(str(costo_spedizione))
            cursor.execute("""INSERT INTO ordini (utente_id, username, subtotale, spedizione, totale)
                              VALUES (%s, %s, %s, %s, %s)""",
                           (utente_id, username, subtotale, spedizione, subtotale + spedizione))
            ordine_id = cursor.lastrowid

            for r in righe:
                cursor.execute("""INSERT INTO righe_ordine (ordine_id, prodotto_id, nome_prodotto, prezzo_unitario, quantita)
                                  VALUES (%s, %s, %s, %s, %s)""",
                               (ordine_id, r["prodotto_id"], r["nome"], r["prezzo"], r["quantita"]))
                # scalo il magazzino; se finiscono i pezzi il prodotto diventa "Esaurito"
                cursor.execute("""UPDATE prodotti
                                  SET quantita = quantita - %s,
                                      disponibilita = IF(quantita = 0, 'Esaurito', disponibilita)
                                  WHERE id = %s""", (r["quantita"], r["prodotto_id"]))

            cursor.execute("DELETE FROM carrello WHERE utente_id = %s", (utente_id,))
        conn.commit()
        return ordine_id
    except Exception:
        conn.rollback()   # annullo tutto quello che era stato fatto nella transazione
        raise
    finally:
        conn.close()


def _ordini_con_righe(where, parametri):
    ordini = [_pulisci(o) for o in leggi(f"SELECT * FROM ordini {where} ORDER BY id DESC", parametri)]
    if not ordini:
        return []
    segnaposto = ", ".join(["%s"] * len(ordini))
    righe = leggi(f"SELECT * FROM righe_ordine WHERE ordine_id IN ({segnaposto}) ORDER BY id",
                  [o["id"] for o in ordini])
    for o in ordini:
        o["righe"] = [_pulisci(r) for r in righe if r["ordine_id"] == o["id"]]
    return ordini


def ordini_utente(utente_id):
    return _ordini_con_righe("WHERE utente_id = %s", (utente_id,))


def tutti_gli_ordini():
    return _ordini_con_righe("", ())