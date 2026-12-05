-- RortSnort schema. Applied idempotently by rortsnort.db.init_db().
PRAGMA foreign_keys = ON;

-- ---------------------------------------------------------------- bookkeeping
CREATE TABLE IF NOT EXISTS sync_state (
  source      TEXT PRIMARY KEY,
  cursor      TEXT,            -- last synced date / page / hash
  updated_at  TEXT NOT NULL DEFAULT (datetime('now')),
  notes       TEXT
);

-- Tracks which PR corrections this database actually applied.
CREATE TABLE IF NOT EXISTS public_data_applied (
  identity        TEXT PRIMARY KEY,
  correction_json TEXT NOT NULL,
  inserted_json   TEXT
);

-- ---------------------------------------------------------------- political
CREATE TABLE IF NOT EXISTS parliaments (
  pid              INTEGER PRIMARY KEY,   -- APH PID (1 = First Parliament)
  name             TEXT NOT NULL,
  election_date    TEXT NOT NULL,
  opening_date     TEXT,
  dissolution_date TEXT,
  end_date         TEXT                   -- APH ParliamentEnd (day before next parliament's term begins)
);

CREATE TABLE IF NOT EXISTS parties (
  party_id        INTEGER PRIMARY KEY,
  name            TEXT NOT NULL UNIQUE,
  abbrev          TEXT,
  branch          TEXT,                   -- 'federal' or state code e.g. 'QLD'
  parent_party_id INTEGER REFERENCES parties(party_id),
  coalition_group TEXT,                   -- e.g. 'COALITION' for LIB/NAT/LNP/CLP, else abbrev
  aec_registered  TEXT,
  aec_deregistered TEXT,
  source          TEXT
);

CREATE TABLE IF NOT EXISTS party_aliases (
  alias     TEXT PRIMARY KEY,             -- normalised string as seen in a source
  party_id  INTEGER NOT NULL REFERENCES parties(party_id)
);

CREATE TABLE IF NOT EXISTS people (
  phid         TEXT PRIMARY KEY,          -- APH parliamentary handbook id
  display_name TEXT NOT NULL,             -- 'DANIEL, Zoe'
  given_names  TEXT,
  surname      TEXT,
  preferred_name TEXT
);

CREATE TABLE IF NOT EXISTS electorates (
  name   TEXT NOT NULL,
  state  TEXT,
  PRIMARY KEY (name, state)
);

CREATE TABLE IF NOT EXISTS member_service (
  id          INTEGER PRIMARY KEY,
  phid        TEXT NOT NULL REFERENCES people(phid),
  chamber     TEXT NOT NULL,              -- 'HoR' | 'Senate'
  electorate  TEXT,                       -- division name (HoR) or state (Senate)
  state       TEXT,
  start_date  TEXT NOT NULL,
  end_date    TEXT,                       -- NULL = current
  note        TEXT
);
CREATE INDEX IF NOT EXISTS ix_ms_elec ON member_service(electorate, start_date);

CREATE TABLE IF NOT EXISTS party_membership (
  id          INTEGER PRIMARY KEY,
  phid        TEXT NOT NULL REFERENCES people(phid),
  party_name  TEXT NOT NULL,
  party_id    INTEGER REFERENCES parties(party_id),
  start_date  TEXT,
  end_date    TEXT
);
CREATE INDEX IF NOT EXISTS ix_pm_phid ON party_membership(phid);

CREATE TABLE IF NOT EXISTS ministries (
  ministry_id INTEGER PRIMARY KEY,
  name        TEXT,
  start_date  TEXT,
  end_date    TEXT,
  raw_json    TEXT
);

CREATE TABLE IF NOT EXISTS ministry_roles (
  id          INTEGER PRIMARY KEY,
  ministry_id INTEGER,
  phid        TEXT,
  role        TEXT,
  start_date  TEXT,
  end_date    TEXT,
  raw_json    TEXT
);

-- Who governed, by date. Built from ministries + data/seed/governments.csv.
CREATE TABLE IF NOT EXISTS governments (
  id                  INTEGER PRIMARY KEY,
  start_date          TEXT NOT NULL,
  end_date            TEXT,
  prime_minister      TEXT,
  government_group    TEXT NOT NULL,      -- coalition_group code e.g. 'ALP' / 'COALITION'
  opposition_group    TEXT NOT NULL,
  opposition_leader   TEXT
);

CREATE TABLE IF NOT EXISTS party_officials (
  id          INTEGER PRIMARY KEY,
  party_name  TEXT NOT NULL,
  party_id    INTEGER REFERENCES parties(party_id),
  branch      TEXT,
  role        TEXT NOT NULL,              -- president|vice_president|treasurer|secretary|state_director|registered_officer|deputy_registered_officer|financial_agent
  person_name TEXT NOT NULL,
  given_names TEXT,
  surname     TEXT,
  start_date  TEXT,
  end_date    TEXT,
  source      TEXT NOT NULL,              -- aec_register|seed_csv
  source_url  TEXT,
  first_seen  TEXT,
  last_seen   TEXT
);
-- AEC rows: one per officer (re-sync extends last_seen). Seed rows: one per term, so repeat terms survive.
CREATE UNIQUE INDEX IF NOT EXISTS ux_po_aec ON party_officials(party_name, role, person_name, source) WHERE source = 'aec_register';
CREATE UNIQUE INDEX IF NOT EXISTS ux_po_seed ON party_officials(party_name, role, person_name, source, start_date) WHERE source <> 'aec_register';

-- ---------------------------------------------------------------- boundaries
CREATE TABLE IF NOT EXISTS electorate_boundary_sets (
  set_id          TEXT PRIMARY KEY,       -- e.g. 'aec_2025'
  source_url      TEXT,
  effective_from  TEXT NOT NULL,          -- election date first used
  effective_to    TEXT                    -- day before next set
);

CREATE TABLE IF NOT EXISTS electorate_boundaries (
  set_id     TEXT NOT NULL REFERENCES electorate_boundary_sets(set_id),
  electorate TEXT NOT NULL,
  state      TEXT,
  geom_wkb   BLOB NOT NULL,               -- WGS84 lon/lat
  minx REAL, miny REAL, maxx REAL, maxy REAL,
  PRIMARY KEY (set_id, electorate)
);

CREATE TABLE IF NOT EXISTS electorate_results (
  electorate   TEXT COLLATE NOCASE NOT NULL,
  state        TEXT COLLATE NOCASE NOT NULL,
  poll_date    TEXT NOT NULL,
  event_kind   TEXT NOT NULL CHECK (event_kind IN ('general','by-election')),
  winner       TEXT NOT NULL,
  party        TEXT NOT NULL,
  winner_votes INTEGER NOT NULL,
  runner_up_votes INTEGER NOT NULL,
  source_url   TEXT NOT NULL,
  PRIMARY KEY (electorate, state, poll_date)
);

-- Every House and Senate candidate from the AEC Tally Room candidate downloads (2004 onward).
-- CandidateID is per election, not per person: the same person gets a new ID each time they stand.
CREATE TABLE IF NOT EXISTS election_candidates (
  event_id     INTEGER NOT NULL,          -- tally-room event ID
  poll_date    TEXT NOT NULL,
  event_kind   TEXT NOT NULL CHECK (event_kind IN ('general','by-election')),
  chamber      TEXT NOT NULL CHECK (chamber IN ('House','Senate')),
  state        TEXT NOT NULL,
  division     TEXT,                      -- NULL for Senate
  candidate_id INTEGER NOT NULL,
  surname      TEXT NOT NULL,
  given_names  TEXT,
  party_ab     TEXT,
  party_name   TEXT,
  elected      INTEGER,                   -- 1|0, NULL where the download does not say (2004, 2005 Werriwa)
  source_url   TEXT NOT NULL,
  PRIMARY KEY (event_id, chamber, candidate_id)
);
CREATE INDEX IF NOT EXISTS ix_candidates_surname ON election_candidates(surname COLLATE NOCASE);

-- Locality/postcode centroids (ABS SAL + POA) used to geocode recipients.
CREATE TABLE IF NOT EXISTS places (
  kind      TEXT NOT NULL,                -- 'suburb' | 'postcode'
  name      TEXT NOT NULL,                -- normalised suburb name or postcode
  state     TEXT,
  lon REAL NOT NULL, lat REAL NOT NULL,
  geom_wkb  BLOB,                         -- polygon, for area-share overlap
  PRIMARY KEY (kind, name, state)  -- state is '' when unknown
);

-- ---------------------------------------------------------------- grants
CREATE TABLE IF NOT EXISTS grant_awards (
  ga_id              TEXT PRIMARY KEY,    -- e.g. GA603649 (parent id; variations in grant_award_versions)
  uuid               TEXT,
  agency             TEXT,
  program            TEXT,
  sub_program        TEXT,
  category           TEXT,
  go_id              TEXT,
  selection_process  TEXT,
  purpose            TEXT,
  approval_date      TEXT,
  publish_date       TEXT,
  start_date         TEXT,
  end_date           TEXT,
  value              REAL,
  variation_value    REAL,                -- sum of variation deltas (GA…-Vn rows)
  total_value        REAL,                -- value + variation_value
  recipient_name     TEXT,
  recipient_abn      TEXT,
  recipient_suburb   TEXT,
  recipient_postcode TEXT,
  recipient_state    TEXT,
  recipient_country  TEXT,
  activity_location  TEXT,                -- free text "grant activity location(s)" when given
  delivery_postcode  TEXT,                -- "Grant Delivery Location": where the grant is delivered, if published
  delivery_state     TEXT,
  delivery_country   TEXT,
  detail_fetched_at  TEXT,
  raw_json           TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_ga_abn ON grant_awards(recipient_abn);
CREATE INDEX IF NOT EXISTS ix_ga_appr ON grant_awards(approval_date);

CREATE TABLE IF NOT EXISTS grant_award_versions (
  ga_version_id TEXT PRIMARY KEY,         -- e.g. GA603649-V1
  ga_id         TEXT NOT NULL,
  publish_date  TEXT,
  value         REAL,
  reason        TEXT,
  raw_json      TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_gav_ga ON grant_award_versions(ga_id);

CREATE TABLE IF NOT EXISTS grant_opportunities (
  go_id             TEXT PRIMARY KEY,
  uuid              TEXT,
  title             TEXT,
  agency            TEXT,
  go_type           TEXT,
  selection_process TEXT,
  publish_date      TEXT,
  close_date        TEXT,
  description       TEXT,
  raw_json          TEXT NOT NULL,
  fetched_at        TEXT
);

-- ---------------------------------------------------------------- tenders
CREATE TABLE IF NOT EXISTS contracts (
  cn_id            TEXT PRIMARY KEY,      -- CN4291028 or CN4291028-A1
  parent_cn        TEXT,
  ocid             TEXT,
  agency           TEXT,
  agency_abn       TEXT,
  title            TEXT,
  description      TEXT,
  unspsc           TEXT,
  procurement_method TEXT,
  value            REAL,
  amendment_value  REAL,
  date_signed      TEXT,
  publish_date     TEXT,
  start_date       TEXT,
  end_date         TEXT,
  status           TEXT,
  raw_json         TEXT NOT NULL,
  version          INTEGER,               -- version held: 0 = original notice, N = amendment AN
  published_value  REAL,                  -- value as AusTender published it for that version
  value_note       TEXT,                  -- why `value` differs from published_value, when it does
  withdrawn        INTEGER NOT NULL DEFAULT 0  -- 1: the agency withdrew the notice (cancelled, no active version); left
                                               -- out of every list and total unless a filter asks for it
);
CREATE INDEX IF NOT EXISTS ix_cn_signed ON contracts(date_signed);

-- Every published version of a contract (original notice and each amendment), kept so the held value can be
-- checked against the history. AusTender republished many histories with one shared timestamp, so the version
-- number, not the release date, decides which is newest.
CREATE TABLE IF NOT EXISTS contract_versions (
  cn_id        TEXT NOT NULL,
  version      INTEGER NOT NULL,          -- 0 = original notice, N = amendment AN
  release_id   TEXT,
  release_date TEXT,
  value        REAL,
  status       TEXT,
  PRIMARY KEY (cn_id, version)
);

CREATE TABLE IF NOT EXISTS contract_suppliers (
  cn_id      TEXT NOT NULL REFERENCES contracts(cn_id) ON DELETE CASCADE,
  name       TEXT,
  abn        TEXT,
  locality   TEXT,
  region     TEXT,
  postcode   TEXT,
  country    TEXT,
  PRIMARY KEY (cn_id, name)
);
CREATE INDEX IF NOT EXISTS ix_cs_abn ON contract_suppliers(abn);

-- ---------------------------------------------------------------- entities
CREATE TABLE IF NOT EXISTS abr_entities (
  abn           TEXT PRIMARY KEY,
  status        TEXT,
  status_from   TEXT,
  entity_type   TEXT,
  entity_type_code TEXT,
  name          TEXT,                     -- legal/main name (individuals: "Given Surname")
  given_names   TEXT,
  surname       TEXT,
  state         TEXT,
  postcode      TEXT,
  acn           TEXT,                     -- ASIC number
  gst_from      TEXT,
  dgr_from      TEXT,
  source        TEXT,                     -- bulk|api
  updated_at    TEXT
);
CREATE INDEX IF NOT EXISTS ix_abr_acn ON abr_entities(acn);

CREATE TABLE IF NOT EXISTS abr_names (
  abn       TEXT NOT NULL,
  name_type TEXT NOT NULL,                -- BN (business) | TRD (trading) | OTN (other) | MN (main, historic)
  name      TEXT NOT NULL,
  PRIMARY KEY (abn, name_type, name)
);

CREATE TABLE IF NOT EXISTS abr_history (
  abn        TEXT NOT NULL,
  kind       TEXT NOT NULL,               -- name|status|address|entity_type
  value      TEXT,
  from_date  TEXT,
  to_date    TEXT,
  PRIMARY KEY (abn, kind, value, from_date)
);

CREATE TABLE IF NOT EXISTS asic_companies (
  acn             TEXT PRIMARY KEY,
  abn             TEXT,
  name            TEXT,
  company_type    TEXT,
  company_class   TEXT,
  sub_class       TEXT,
  status          TEXT,
  registered      TEXT,
  deregistered    TEXT,
  previous_names  TEXT,                   -- JSON list (dataset has one row per name; collapsed here)
  state_of_reg    TEXT
);
CREATE INDEX IF NOT EXISTS ix_asic_abn ON asic_companies(abn);

-- Director data is hand-curated in data/public/curated/company_officers.jsonl.
-- Use the ABN or the sourced organisation name when an ACN is unavailable.
CREATE TABLE IF NOT EXISTS company_officers (
  acn         TEXT NOT NULL,
  person_name TEXT NOT NULL,
  role        TEXT,
  appointed   TEXT,
  ceased      TEXT,
  source      TEXT,
  abn         TEXT,
  company     TEXT,
  body        TEXT,                       -- board|executive|committee
  source_url  TEXT,
  notes       TEXT,
  former_mp   TEXT,                       -- yes|name_match_only|''
  former_mp_detail TEXT,
  aec_donor   TEXT,                       -- possible|possible_weak|name_match_only|''
  aec_donor_detail TEXT
);
CREATE INDEX IF NOT EXISTS ix_officers_abn ON company_officers(abn);
CREATE UNIQUE INDEX IF NOT EXISTS ix_officers_membership ON company_officers(
  COALESCE(NULLIF(acn,''), NULLIF(abn,''), company), person_name, role, appointed, COALESCE(body,'')
);

-- Public endorsements of an organisation (e.g. Coal Australia's supporters page). Reference data, not matched.
CREATE TABLE IF NOT EXISTS endorsements (
  id             INTEGER PRIMARY KEY,
  endorsed_org   TEXT NOT NULL,
  endorsed_abn   TEXT,
  person_name    TEXT NOT NULL,
  title          TEXT,                    -- as shown on the page
  affiliated_org TEXT,
  category       TEXT,                    -- industry_leader|politician|associate_member
  former_mp      TEXT,
  former_mp_detail TEXT,
  aec_donor      TEXT,
  aec_donor_detail TEXT,
  source_url     TEXT,
  notes          TEXT,
  source         TEXT
);

-- Canonical normalised names for every entity, used by both matchers.
CREATE TABLE IF NOT EXISTS entity_names (
  abn        TEXT,
  raw_name   TEXT NOT NULL,
  norm_name  TEXT NOT NULL,
  trust_name TEXT,                        -- normalised trust name if this is a trust
  trustee    TEXT,                        -- normalised trustee name if given
  origin     TEXT NOT NULL,               -- grant_recipient|contract_supplier|abr_main|abr_business|asic|asic_previous
  PRIMARY KEY (abn, raw_name, origin)
);
CREATE INDEX IF NOT EXISTS ix_en_norm ON entity_names(norm_name);
CREATE INDEX IF NOT EXISTS ix_en_trust ON entity_names(trust_name);

-- ---------------------------------------------------------------- AEC political finance
CREATE TABLE IF NOT EXISTS aec_receipts (
  id            INTEGER PRIMARY KEY,
  fy            TEXT NOT NULL,
  return_type   TEXT,
  recipient_name TEXT,
  recipient_party_id INTEGER REFERENCES parties(party_id),
  received_from TEXT,
  receipt_type  TEXT,
  value         REAL
);
CREATE INDEX IF NOT EXISTS ix_aecr_from ON aec_receipts(received_from);

CREATE TABLE IF NOT EXISTS aec_donations_made (
  id            INTEGER PRIMARY KEY,
  fy            TEXT NOT NULL,
  donor_name    TEXT,
  donation_to   TEXT,
  recipient_party_id INTEGER REFERENCES parties(party_id),
  date          TEXT,
  value         REAL
);

CREATE TABLE IF NOT EXISTS aec_returns (
  id                 INTEGER PRIMARY KEY,
  fy                 TEXT NOT NULL,
  kind               TEXT NOT NULL,
  name               TEXT,
  lodged_on_behalf_of TEXT,
  associated_parties TEXT,
  total_receipts     REAL,
  total_payments     REAL,
  total_debts        REAL,
  total_donations_made REAL,
  total_donations_received REAL,
  raw_json           TEXT
);

-- Distinct counterparty names in AEC data, normalised: the unit that gets matched to entities.
CREATE TABLE IF NOT EXISTS aec_names (
  raw_name    TEXT PRIMARY KEY,
  norm_name   TEXT NOT NULL,
  trust_name  TEXT,
  trustee     TEXT,
  total_value REAL,
  n_rows      INTEGER
);
CREATE INDEX IF NOT EXISTS ix_aecn_norm ON aec_names(norm_name);
CREATE INDEX IF NOT EXISTS ix_aecn_trust ON aec_names(trust_name);

-- ---------------------------------------------------------------- state & territory political finance
-- Itemised gifts/donations from state and territory electoral commissions. Each source is reloaded in full
-- (DELETE WHERE source=?), so ids are not stable; use (source, source_ref) to refer to a row.
-- direction='received' rows come from recipients' returns; 'made' rows from donors' returns and may duplicate
-- a 'received' row, so sum only one direction.
CREATE TABLE IF NOT EXISTS state_donations (
  id              INTEGER PRIMARY KEY,
  jurisdiction    TEXT NOT NULL,           -- NSW|VIC|QLD|WA|TAS|NT
  source          TEXT NOT NULL,           -- e.g. qld_eds, vic_vec, nsw_efa, wa_ods, tas_tec, nt_ntec
  source_ref      TEXT,                    -- record id / disclosure id in the source, where it has one
  level           TEXT NOT NULL DEFAULT 'state', -- state|local
  direction       TEXT NOT NULL DEFAULT 'received', -- received|made
  period          TEXT,                    -- financial year (e.g. 2024-25) or reporting period as published
  event           TEXT,                    -- election event, where given
  donor_name      TEXT,
  donor_abn       TEXT,
  donor_address   TEXT,
  donor_suburb    TEXT,
  donor_state     TEXT,
  donor_postcode  TEXT,
  recipient_name  TEXT,
  recipient_type  TEXT,                    -- party|candidate|elected member|associated entity|third party|...
  recipient_party TEXT,                    -- party as published (may differ from recipient for candidates)
  recipient_party_id INTEGER REFERENCES parties(party_id),
  electorate      TEXT,
  date_made       TEXT,                    -- ISO date
  date_received   TEXT,
  amount          REAL,
  gift_type       TEXT,                    -- money|in kind|... as published
  disclosure_type TEXT,                    -- the source's own category for the row
  source_url      TEXT,
  raw_json        TEXT
);
CREATE INDEX IF NOT EXISTS ix_sd_source ON state_donations(source, source_ref);
CREATE INDEX IF NOT EXISTS ix_sd_donor ON state_donations(donor_name);
CREATE INDEX IF NOT EXISTS ix_sd_juris ON state_donations(jurisdiction, date_made);

-- Distinct state donor names, normalised like aec_names: the unit matched to entities.
CREATE TABLE IF NOT EXISTS state_donor_names (
  raw_name    TEXT PRIMARY KEY,
  norm_name   TEXT NOT NULL,
  trust_name  TEXT,
  trustee     TEXT,
  total_value REAL,
  n_rows      INTEGER,
  jurisdictions TEXT                       -- comma-separated, e.g. 'NSW,QLD'
);
CREATE INDEX IF NOT EXISTS ix_sdn_norm ON state_donor_names(norm_name);

-- ---------------------------------------------------------------- Register of Lobbyists (lobbyists.ag.gov.au)
CREATE TABLE IF NOT EXISTS lobby_firms (
  org_id          TEXT PRIMARY KEY,
  name            TEXT,
  trading_name    TEXT,
  abn             TEXT,
  registered_on   TEXT,
  deregistered_on TEXT                    -- NULL while the firm is on the register
);
CREATE INDEX IF NOT EXISTS ix_lf_abn ON lobby_firms(abn);
CREATE TABLE IF NOT EXISTS lobby_lobbyists (
  id                INTEGER PRIMARY KEY,
  org_id            TEXT REFERENCES lobby_firms(org_id),
  name              TEXT NOT NULL,
  position          TEXT,
  former_rep        INTEGER,              -- 1 = former government representative (ministerial staff, MP, senior official…)
  previous_position TEXT,
  cessation_date    TEXT,                 -- when they left that government role
  published_on      TEXT,
  ended_on          TEXT                  -- removed from the firm's listing
);
CREATE INDEX IF NOT EXISTS ix_ll_org ON lobby_lobbyists(org_id);
CREATE TABLE IF NOT EXISTS lobby_clients (
  id           INTEGER PRIMARY KEY,
  org_id       TEXT REFERENCES lobby_firms(org_id),
  name         TEXT NOT NULL,
  abn          TEXT,
  published_on TEXT,
  ended_on     TEXT
);
CREATE INDEX IF NOT EXISTS ix_lc_org ON lobby_clients(org_id);
CREATE INDEX IF NOT EXISTS ix_lc_abn ON lobby_clients(abn);
CREATE TABLE IF NOT EXISTS lobby_owners (
  id           INTEGER PRIMARY KEY,
  org_id       TEXT REFERENCES lobby_firms(org_id),
  name         TEXT NOT NULL,
  is_business  INTEGER,
  published_on TEXT,
  ended_on     TEXT
);

-- ---------------------------------------------------------------- derived links
CREATE TABLE IF NOT EXISTS award_context (
  kind           TEXT NOT NULL,           -- grant|contract
  award_id       TEXT NOT NULL,
  basis_date     TEXT,
  basis_field    TEXT,
  parliament_pid INTEGER REFERENCES parliaments(pid),
  period         TEXT,                    -- sitting|caretaker|unknown
  government_id  INTEGER REFERENCES governments(id),
  PRIMARY KEY (kind, award_id)
);

CREATE TABLE IF NOT EXISTS award_location (
  kind           TEXT NOT NULL,
  award_id       TEXT NOT NULL,
  boundary_set_id TEXT,
  electorate     TEXT,
  state          TEXT,
  method         TEXT,                    -- how it was placed, e.g. delivery_postcode, suburb_postcode, recipient_postcode
  confidence     REAL,
  alternatives_json TEXT,
  address_used   TEXT,
  PRIMARY KEY (kind, award_id)
);

CREATE INDEX IF NOT EXISTS ix_award_location_electorate ON award_location(electorate COLLATE NOCASE, kind, award_id);
CREATE INDEX IF NOT EXISTS ix_award_location_boundary ON award_location(boundary_set_id, kind, electorate COLLATE NOCASE);

CREATE TABLE IF NOT EXISTS award_member (
  kind           TEXT NOT NULL,
  award_id       TEXT NOT NULL,
  electorate     TEXT,
  phid           TEXT,
  member_name    TEXT,
  party_name     TEXT,
  party_group    TEXT,
  alignment      TEXT,                    -- government|opposition|crossbench|vacant|unknown
  PRIMARY KEY (kind, award_id)
);

-- Grant recipients / contract suppliers that are registered lobbying firms or lobbyists' clients (rebuilt by `link`).
CREATE TABLE IF NOT EXISTS entity_lobbying (
  abn          TEXT NOT NULL,
  role         TEXT NOT NULL,             -- lobbying_firm|client
  org_id       TEXT NOT NULL,             -- the lobbying firm
  firm_name    TEXT,
  client_name  TEXT,                      -- name on the register (role=client)
  matched_on   TEXT,                      -- abn|name
  since        TEXT,
  until        TEXT,
  PRIMARY KEY (abn, role, org_id, client_name)
);
-- One flat row per grant for the overview/parliament/grant-list aggregates (rebuilt by `link`).
CREATE TABLE IF NOT EXISTS grant_facts (
  ga_id          TEXT PRIMARY KEY,
  total_value    REAL,
  agency         TEXT,
  category       TEXT,
  selection_process TEXT,
  basis_date     TEXT,
  month          TEXT,
  parliament_pid INTEGER,
  period         TEXT,
  government_id  INTEGER,
  electorate     TEXT,
  alignment      TEXT,
  party_group    TEXT,
  party          TEXT,
  located        INTEGER,
  confidence     REAL,
  recipient_name TEXT,
  member_name    TEXT
);
CREATE INDEX IF NOT EXISTS ix_gf_pid ON grant_facts(parliament_pid);
CREATE INDEX IF NOT EXISTS ix_gf_agency ON grant_facts(agency);
CREATE INDEX IF NOT EXISTS ix_gf_electorate ON grant_facts(electorate);
CREATE INDEX IF NOT EXISTS ix_gf_value ON grant_facts(total_value);
CREATE INDEX IF NOT EXISTS ix_gf_date ON grant_facts(basis_date);

-- One flat row per contract for the contract list's filters and column sorts (rebuilt by `link`).
CREATE TABLE IF NOT EXISTS contract_facts (
  cn_id          TEXT PRIMARY KEY,
  value          REAL,
  date_signed    TEXT,
  agency         TEXT,
  supplier       TEXT,                    -- first supplier's name (contracts almost always have one)
  abn            TEXT,                    -- first supplier's ABN
  parliament_pid INTEGER,
  government_id  INTEGER,
  period         TEXT,
  electorate     TEXT,
  alignment      TEXT,
  withdrawn      INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS ix_cf_value ON contract_facts(value);
CREATE INDEX IF NOT EXISTS ix_cf_date ON contract_facts(date_signed);
CREATE INDEX IF NOT EXISTS ix_cf_agency ON contract_facts(agency, value);
CREATE INDEX IF NOT EXISTS ix_cf_abn ON contract_facts(abn);
CREATE INDEX IF NOT EXISTS ix_cf_pid ON contract_facts(parliament_pid, value);
CREATE INDEX IF NOT EXISTS ix_cf_electorate ON contract_facts(electorate, value);

CREATE TABLE IF NOT EXISTS name_matches (
  id            INTEGER PRIMARY KEY,
  kind          TEXT NOT NULL,            -- grant|contract
  award_id      TEXT NOT NULL,
  abn           TEXT,
  entity_name   TEXT NOT NULL,
  person_kind   TEXT NOT NULL,            -- mp|party_official
  person_ref    TEXT NOT NULL,            -- phid or party_officials.id
  person_name   TEXT NOT NULL,
  person_role   TEXT,
  match_type    TEXT NOT NULL,
  score         REAL NOT NULL,
  matched_on    TEXT,
  review_status TEXT NOT NULL DEFAULT 'unreviewed',
  notes         TEXT,
  UNIQUE (kind, award_id, person_kind, person_ref, entity_name)
);

CREATE TABLE IF NOT EXISTS donor_matches (
  id            INTEGER PRIMARY KEY,
  aec_name      TEXT NOT NULL,
  abn           TEXT,
  entity_name   TEXT NOT NULL,
  tier          TEXT NOT NULL,            -- high|medium|low
  score         REAL NOT NULL,
  matched_on    TEXT NOT NULL,            -- exact_name|trust_name|trustee|fuzzy
  review_status TEXT NOT NULL DEFAULT 'unreviewed',
  notes         TEXT,
  UNIQUE (aec_name, abn, entity_name)
);

-- State/territory donor names ↔ entities. Same tiers and keys as donor_matches.
CREATE TABLE IF NOT EXISTS state_donor_matches (
  id            INTEGER PRIMARY KEY,
  donor_name    TEXT NOT NULL,
  abn           TEXT,
  entity_name   TEXT NOT NULL,
  tier          TEXT NOT NULL,            -- high|medium|low
  score         REAL NOT NULL,
  matched_on    TEXT NOT NULL,            -- exact_name|trust_name|trustee|fuzzy|abn
  review_status TEXT NOT NULL DEFAULT 'unreviewed',
  notes         TEXT,
  UNIQUE (donor_name, abn, entity_name)
);
CREATE INDEX IF NOT EXISTS ix_sdm_abn ON state_donor_matches(abn);

-- Review decisions survive re-linking (keyed on natural keys, re-applied after each link run).
CREATE TABLE IF NOT EXISTS reviews (
  table_name  TEXT NOT NULL,
  natural_key TEXT NOT NULL,
  status      TEXT NOT NULL,
  notes       TEXT,
  reviewed_at TEXT NOT NULL DEFAULT (datetime('now')),
  PRIMARY KEY (table_name, natural_key)
);

-- Share of each place's (suburb or postcode) area falling in each electorate, per boundary set.
CREATE TABLE IF NOT EXISTS place_electorates (
  set_id     TEXT NOT NULL,
  kind       TEXT NOT NULL,               -- suburb|postcode
  name       TEXT NOT NULL,
  state      TEXT NOT NULL DEFAULT '',
  electorate TEXT NOT NULL,
  share      REAL NOT NULL,
  PRIMARY KEY (set_id, kind, name, state, electorate)
);

-- Automated "unusual" markers on grants (recomputed by `rortsnort link flags`). Leads for review, not findings.
-- Company officers, endorsers, lobbyists and lobbying-firm owners whose first name and surname match a
-- federal election candidate. Keyed by the name as written in the source table. Leads, not identities.
CREATE TABLE IF NOT EXISTS candidate_name_matches (
  name        TEXT PRIMARY KEY,
  confidence  TEXT NOT NULL,              -- possible|possible_weak (common surname)
  candidacies INTEGER NOT NULL,
  first_poll  TEXT NOT NULL,
  last_poll   TEXT NOT NULL,
  parties     TEXT NOT NULL,              -- distinct party names, '; '-separated
  detail      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS grant_flags (
  ga_id   TEXT NOT NULL,
  flag    TEXT NOT NULL,
  detail  TEXT,
  PRIMARY KEY (ga_id, flag)
);
CREATE INDEX IF NOT EXISTS ix_flags_flag ON grant_flags(flag);
