# Przegląd OWASP ASVS 5.0 – poziom 1 i 2 (E7-01)

Stan: etap 7a, 2026-12-06. Źródło wymagań: oficjalny plik `OWASP_Application_Security_Verification_Standard_5.0.0_en.csv` (github.com/OWASP/ASVS, wydanie 5.0.0). Uwzględniono wszystkie wymagania poziomów L1 i L2 (253 z 345). Treść wymagań skrócona do pierwszych słów – pełna w źródle.

Ocena to **samoocena zespołu** na podstawie kodu, testów i skanu OWASP ZAP w CI – nie zastępuje zewnętrznego testu penetracyjnego (E7-06c, etap 7b). Wymagania dotyczące serwera produkcyjnego (TLS, HSTS, zapora) zostaną potwierdzone na stagingu (6b/7b).

## 1. Podsumowanie

| Status | Liczba |
|---|---|
| spełnione | 121 |
| poprawione w 7a | 41 |
| częściowo | 18 |
| brak – plan | 1 |
| nie dotyczy | 72 |

**Błąd krytyczny znaleziony w przeglądzie (poprawiony w 7a):** serwowanie zbudowanego frontendu przyjmowało ścieżkę z zakodowanym `../` (`/..%2f..%2fetc/passwd`) i wydawało dowolny plik serwera – w kontenerze także `/proc/self/environ` ze zmiennymi środowiskowymi (SECRET_KEY, hasła bazy, klucze S3). Błąd istniał od wersji 0.1.0, dotyczył też instalacji lokalnej na Windows (pliki komputera dostępne dla każdego, kto mógł połączyć się z portem 8000). Produkcja nie była jeszcze uruchomiona, więc nic nie wyciekło. Skan ZAP go nie wykrył – znaleziony ręcznie. Poprawka: plik musi leżeć wewnątrz katalogu frontendu po rozwiązaniu ścieżki; test regresji `test_spa_static_files_no_path_traversal` i sprawdzenie w teście wdrożenia (ci/e2e.sh).

**Inne poprawki 7a z przeglądu:** hasła dłuższe niż 72 bajty powodowały błąd 500 (bcrypt 5) – teraz bcrypt(SHA-256); lista popularnych haseł 54 → ponad 10 000; słowa kontekstowe; cookie `__Host-`; limit bezczynności sesji 120 min; lista i kończenie własnych sesji; kody zapasowe MFA jako bcrypt; Clear-Site-Data przy wylogowaniu; sprawdzanie sygnatury logo; dziennik pobrań ofert i eksportów; błędy 500 na nietypowych danych (NUL, zbyt długi tekst, liczby poza zakresem) znalezione skanem ZAP → 422.

**Otwarte (brak / częściowo) – żadne nie jest krytyczne ani wysokie:** sprawdzanie haseł w bazie wycieków (6.2.12, wymaga usługi zewnętrznej – decyzja), MFA dla wszystkich ról (6.3.3 – decyzja firmy, J-2), reguły składu hasła (6.2.5), wygasanie hasła startowego i ponowne uwierzytelnienie przy zmianie e-maila (do 4b), ochrona audit_log przed zmianą przez rolę aplikacji (16.4.2), zewnętrzne logi (16.4.3), SBOM i terminy aktualizacji (15.1.x), TLS wewnątrz serwera (12.3.3 – akceptowane przy jednym VPS).

## 2. Skan OWASP ZAP (E7-06a)

Job `deploy-e2e` w CI uruchamia po teście wdrożenia `deploy/ci/zap.sh`: skan bazowy (pasywny) interfejsu przez Caddy oraz skan API (aktywny) według OpenAPI z sesją właściciela (z kodem TOTP) i tokenem CSRF. Reguły przerywające (FAIL): `deploy/ci/zap-rules.tsv` (XSS, SQLi, path traversal, wstrzykiwanie poleceń, XXE, SSTI, brak CSP/nosniff/ochrony ramek, cookie bez HttpOnly/SameSite, ujawnianie błędów). Raporty HTML/JSON w artefakcie joba.

Wynik lokalny (2026-12-06): skan bazowy 0 FAIL, 3 ostrzeżenia – `10055` CSP style-src 'unsafe-inline' (wymagane przez Mantine, ryzyko niskie: skrypty inline zablokowane), `10027` komentarze w zminifikowanym JS (biblioteki), `10109` informacja „nowoczesna aplikacja”. Skan API: wynik w TESTING_REPORT §13.

## 3. Tabela wymagań


### V1 Encoding and Sanitization

| ID | L | Wymaganie (skrót) | Status | Uzasadnienie / dowód |
|---|---|---|---|---|
| V1.1.1 | 2 | input is decoded or unescaped into a canonical form only once, it is only decoded when encoded data in that fo… | spełnione | FastAPI/Starlette dekoduje adres i JSON raz; ścieżki plików porównywane po rozwiązaniu (resolve) – zob. V5.3.2 |
| V1.1.2 | 2 | the application performs output encoding and escaping either as a final step before being used by the interpre… | spełnione | React koduje dane w JSX; PDF (ReportLab) – Paragraph z escape; XLSX – csv_safe_row |
| V1.2.1 | 1 | output encoding for an HTTP response, HTML document, or XML document is relevant for the context required, suc… | spełnione | React (JSX) koduje kontekst HTML; brak dangerouslySetInnerHTML; PDF: tekst użytkownika escapowany |
| V1.2.2 | 1 | when dynamically building URLs, untrusted data is encoded according to its context (e.g., URL encoding or base… | spełnione | adresy budowane z identyfikatorów liczbowych i encodeURIComponent; QR TOTP: otpauth:// z quote() |
| V1.2.3 | 1 | output encoding or escaping is used when dynamically building JavaScript content (including JSON), to avoid ch… | spełnione | JSON tylko przez serializer FastAPI / JSON.stringify |
| V1.2.4 | 1 | data selection or database queries (e.g., SQL, HQL, NoSQL, Cypher) use parameterized queries, ORMs, entity fra… | spełnione | SQLAlchemy ORM / parametry; f-stringi w SQL tylko z nazwami tabel z metadanych w narzędziach operatora |
| V1.2.5 | 1 | the application protects against OS command injection and that operating system calls use parameterized OS que… | spełnione | aplikacja nie uruchamia poleceń systemowych z danymi użytkownika (WAL-G w osobnym kontenerze, bez danych z żądań) |
| V1.2.6 | 2 | the application protects against LDAP injection vulnerabilities, or that specific security controls to prevent… | nie dotyczy | brak LDAP, XPath, LaTeX |
| V1.2.7 | 2 | the application is protected against XPath injection attacks by using query parameterization or precompiled qu… | nie dotyczy | brak LDAP, XPath, LaTeX |
| V1.2.8 | 2 | LaTeX processors are configured securely (such as not using the "--shell-escape" flag) and an allowlist of com… | nie dotyczy | brak LDAP, XPath, LaTeX |
| V1.2.9 | 2 | the application escapes special characters in regular expressions (typically using a backslash) to prevent the… | spełnione | wyszukiwanie przez ILIKE z parametrem / pg_trgm; brak wyrażeń regularnych budowanych z danych użytkownika |
| V1.3.1 | 1 | all untrusted HTML input from WYSIWYG editors or similar is sanitized using a well-known and secure HTML sanit… | nie dotyczy | brak edytora WYSIWYG – pola tekstowe renderowane jako tekst |
| V1.3.2 | 1 | the application avoids the use of eval() or other dynamic code execution features such as Spring Expression La… | spełnione | brak eval/new Function (sprawdzone w kodzie frontendu i backendu) |
| V1.3.3 | 2 | data being passed to a potentially dangerous context is sanitized beforehand to enforce safety measures, such … | spełnione | nazwy plików w Content-Disposition oczyszczane (_safe); komórki XLSX/CSV z = + - @ poprzedzane apostrofem |
| V1.3.4 | 2 | user-supplied Scalable Vector Graphics (SVG) scriptable content is validated or sanitized to contain only tags… | spełnione | logo: tylko PNG/JPG (sprawdzana sygnatura pliku – poprawka 7a); SVG od użytkownika nieprzyjmowane |
| V1.3.5 | 2 | the application sanitizes or disables user-supplied scriptable or expression template language content, such a… | nie dotyczy | brak Markdown/CSS/XSL od użytkownika |
| V1.3.6 | 2 | the application protects against Server-side Request Forgery (SSRF) attacks, by validating untrusted data agai… | spełnione | aplikacja nie pobiera adresów podanych przez użytkownika; jedyne wyjście: heartbeat z konfiguracji operatora i S3 z konfiguracji |
| V1.3.7 | 2 | the application protects against template injection attacks by not allowing templates to be built based on unt… | spełnione | szablony PDF w kodzie; dane użytkownika tylko jako wartości |
| V1.3.8 | 2 | the application appropriately sanitizes untrusted input before use in Java Naming and Directory Interface (JND… | nie dotyczy | brak JNDI i memcache |
| V1.3.9 | 2 | the application sanitizes content before it is sent to memcache to prevent injection attacks. | nie dotyczy | brak JNDI i memcache |
| V1.3.10 | 2 | format strings which might resolve in an unexpected or malicious way when used are sanitized before being proc… | spełnione | brak formatowania łańcuchów szablonem od użytkownika (Python f-string tylko na stałych) |
| V1.3.11 | 2 | the application sanitizes user input before passing to mail systems to protect against SMTP or IMAP injection. | nie dotyczy | brak wysyłki e-mail (wróci w 4b – wtedy biblioteka z kodowaniem nagłówków) |
| V1.4.1 | 2 | the application uses memory-safe string, safer memory copy and pointer arithmetic to detect or prevent stack, … | spełnione | Python i TypeScript – języki z zarządzaniem pamięcią; kwoty jako Decimal z kontrolą zakresu (Pydantic) |
| V1.4.2 | 2 | sign, range, and input validation techniques are used to prevent integer overflows. | spełnione | Python i TypeScript – języki z zarządzaniem pamięcią; kwoty jako Decimal z kontrolą zakresu (Pydantic) |
| V1.4.3 | 2 | dynamically allocated memory and resources are released, and that references or pointers to freed memory are r… | spełnione | Python i TypeScript – języki z zarządzaniem pamięcią; kwoty jako Decimal z kontrolą zakresu (Pydantic) |
| V1.5.1 | 1 | the application configures XML parsers to use a restrictive configuration and that unsafe features such as res… | poprawione w 7a | XLSX czytany przez openpyxl – bez pakietu defusedxml nie chroni przed atakami XML; dodany w 7a (test), plus limit rozpakowania |
| V1.5.2 | 2 | deserialization of untrusted data enforces safe input handling, such as using an allowlist of object types or … | spełnione | brak pickle/yaml.load; kopia firmy to JSON z walidacją pól |

### V2 Validation and Business Logic

| ID | L | Wymaganie (skrót) | Status | Uzasadnienie / dowód |
|---|---|---|---|---|
| V2.1.1 | 1 | the application's documentation defines input validation rules for how to check the validity of data items aga… | spełnione | reguły walidacji w schematach Pydantic (docs/API_DOCUMENTATION.md generowana z kodu) |
| V2.1.2 | 2 | the application's documentation defines how to validate the logical and contextual consistency of combined dat… | częściowo | spójność danych (np. ilości ≥ 0, waluta projektu) w kodzie i testach; brak osobnego opisu reguł łączonych – do uzupełnienia w 7b |
| V2.1.3 | 2 | expectations for business logic limits and validations are documented, including both per-user and globally ac… | poprawione w 7a | limity: zapytania/min, import ≤ 10 MB i 20 000 wierszy, rozmiar żądania 25 MB – opisane w SECURITY_PLAN i DEPLOYMENT_GUIDE |
| V2.2.1 | 1 | input is validated to enforce business or functional expectations for that input. This should either use posit… | spełnione | walidacja po stronie serwera (Pydantic, Decimal, enumy); frontend tylko pomocniczo |
| V2.2.2 | 1 | the application is designed to enforce input validation at a trusted service layer. While client-side validati… | spełnione | walidacja po stronie serwera (Pydantic, Decimal, enumy); frontend tylko pomocniczo |
| V2.2.3 | 2 | the application ensures that combinations of related data items are reasonable according to the pre-defined ru… | spełnione | np. sekcja musi należeć do projektu, odwołania do obiektów tej samej firmy (etap 3b) |
| V2.3.1 | 1 | the application will only process business logic flows for the same user in the expected sequential step order… | spełnione | przepływy: hasło → MFA → dostęp; wymuszona zmiana hasła; oferta tylko z zatwierdzonej wersji (etap 5) |
| V2.3.2 | 2 | business logic limits are implemented per the application's documentation to avoid business logic flaws being … | poprawione w 7a | limity z V2.1.3 wdrożone i testowane (test_security.py) |
| V2.3.3 | 2 | transactions are being used at the business logic level such that either a business logic operation succeeds i… | spełnione | jedna transakcja na żądanie; anonimizacja, usuwanie firmy i retencja w jednej transakcji |
| V2.3.4 | 2 | business logic level locking mechanisms are used to ensure that limited quantity resources (such as theater se… | spełnione | numeracja wersji i ofert z blokadą wiersza (etap 2) |
| V2.4.1 | 2 | anti-automation controls are in place to protect against excessive calls to application functions that could l… | poprawione w 7a | limity zapytań na użytkownika/IP i osobne dla ciężkich operacji (PDF, XLSX, import, eksport) |

### V3 Web Frontend Security

| ID | L | Wymaganie (skrót) | Status | Uzasadnienie / dowód |
|---|---|---|---|---|
| V3.2.1 | 1 | security controls are in place to prevent browsers from rendering content or functionality in HTTP responses i… | spełnione | Content-Type ustawiany przez serwer, X-Content-Type-Options: nosniff, pliki z Content-Disposition: attachment |
| V3.2.2 | 1 | content intended to be displayed as text, rather than rendered as HTML, is handled using safe rendering functi… | spełnione | React renderuje tekst (textContent); brak wstawiania HTML |
| V3.3.1 | 1 | cookies have the 'Secure' attribute set, and if the '\__Host-' prefix is not used for the cookie name, the '__… | poprawione w 7a | Secure w produkcji + prefiks __Host- (7a); lokalna instalacja Windows działa po HTTP – bez Secure |
| V3.3.2 | 2 | each cookie's 'SameSite' attribute value is set according to the purpose of the cookie, to limit exposure to u… | spełnione | SameSite=Lax + token CSRF w nagłówku dla zapisów |
| V3.3.3 | 2 | cookies have the '__Host-' prefix for the cookie name unless they are explicitly designed to be shared with ot… | poprawione w 7a | __Host-wyceny_session, __Host-wyceny_csrf w produkcji (7a) |
| V3.3.4 | 2 | if the value of a cookie is not meant to be accessible to client-side scripts (such as a session token), the c… | spełnione | cookie sesji HttpOnly; czytelne jest tylko cookie CSRF (z innym losowym tokenem) |
| V3.4.1 | 1 | a Strict-Transport-Security header field is included on all responses to enforce an HTTP Strict Transport Secu… | spełnione | HSTS max-age 1 rok + includeSubDomains ustawia Caddy (HTTPS); sprawdzenie na stagingu w 7b |
| V3.4.2 | 1 | the Cross-Origin Resource Sharing (CORS) Access-Control-Allow-Origin header field is a fixed value by the appl… | spełnione | CORS: stała lista CORS_ORIGINS z konfiguracji |
| V3.4.3 | 2 | HTTP responses include a Content-Security-Policy response header field which defines directives to ensure the … | poprawione w 7a | CSP default-src 'self', script-src 'self', bez skryptów inline (7a); style 'unsafe-inline' wymagane przez Mantine – ostrzeżenie ZAP 10055, uzasadnione |
| V3.4.4 | 2 | all HTTP responses contain an 'X-Content-Type-Options: nosniff' header field. This instructs browsers not to u… | poprawione w 7a | nosniff na wszystkich odpowiedziach (aplikacja, 7a) |
| V3.4.5 | 2 | the application sets a referrer policy to prevent leakage of technically sensitive data to third-party service… | poprawione w 7a | Referrer-Policy: strict-origin-when-cross-origin (7a) |
| V3.4.6 | 2 | the web application uses the frame-ancestors directive of the Content-Security-Policy header field for every H… | poprawione w 7a | frame-ancestors 'none' w CSP (7a) |
| V3.5.1 | 1 | Verify that, if the application does not rely on the CORS preflight mechanism to prevent disallowed cross-orig… | spełnione | zapisy wymagają nagłówka X-CSRF-Token zgodnego z sesją (poza Bearer w testach) |
| V3.5.2 | 1 | Verify that, if the application relies on the CORS preflight mechanism to prevent disallowed cross-origin use … | spełnione | nie polegamy wyłącznie na preflight – patrz V3.5.1 |
| V3.5.3 | 1 | HTTP requests to sensitive functionality use appropriate HTTP methods such as POST, PUT, PATCH, or DELETE, and… | spełnione | zmiany tylko POST/PUT/PATCH/DELETE; GET nie zmienia danych (wyjątek: zapis w dzienniku pobrania – nie zmienia danych biznesowych) |
| V3.5.4 | 2 | separate applications are hosted on different hostnames to leverage the restrictions provided by same-origin p… | spełnione | jedna aplikacja na domenie; staging na osobnej subdomenie (6b) |
| V3.5.5 | 2 | messages received by the postMessage interface are discarded if the origin of the message is not trusted, or i… | nie dotyczy | brak postMessage |
| V3.7.1 | 2 | the application only uses client-side technologies which are still supported and considered secure. Examples o… | spełnione | React 18, przeglądarki wspierane; brak wtyczek |
| V3.7.2 | 2 | the application will only automatically redirect the user to a different hostname or domain (which is not cont… | spełnione | brak przekierowań na adresy z parametrów |

### V4 API and Web Service

| ID | L | Wymaganie (skrót) | Status | Uzasadnienie / dowód |
|---|---|---|---|---|
| V4.1.1 | 1 | every HTTP response with a message body contains a Content-Type header field that matches the actual content o… | spełnione | FastAPI ustawia Content-Type z charset; pliki z właściwym typem |
| V4.1.2 | 2 | only user-facing endpoints (intended for manual web-browser access) automatically redirect from HTTP to HTTPS,… | spełnione | Caddy przekierowuje HTTP→HTTPS; API za tym samym proxy (sprawdzenie w 7b na stagingu) |
| V4.1.3 | 2 | any HTTP header field used by the application and set by an intermediary layer, such as a load balancer, a web… | spełnione | Caddy nadpisuje X-Forwarded-For (nie ufa nagłówkom klienta); uvicorn --proxy-headers tylko z sieci kontenerów |
| V4.2.1 | 2 | all application components (including load balancers, firewalls, and application servers) determine boundaries… | spełnione | Caddy + uvicorn (h11) – standardowe parsowanie HTTP/1.1 i HTTP/2 |
| V4.3.1 | 2 | a query allowlist, depth limiting, amount limiting, or query cost analysis is used to prevent GraphQL or data … | nie dotyczy | brak GraphQL |
| V4.3.2 | 2 | GraphQL introspection queries are disabled in the production environment unless the GraphQL API is meant to be… | nie dotyczy | brak GraphQL |
| V4.4.1 | 1 | WebSocket over TLS (WSS) is used for all WebSocket connections. | nie dotyczy | brak WebSocket |
| V4.4.2 | 2 | Verify that, during the initial HTTP WebSocket handshake, the Origin header field is checked against a list of… | nie dotyczy | brak WebSocket |
| V4.4.3 | 2 | Verify that, if the application's standard session management cannot be used, dedicated tokens are being used … | nie dotyczy | brak WebSocket |
| V4.4.4 | 2 | dedicated WebSocket session management tokens are initially obtained or validated through the previously authe… | nie dotyczy | brak WebSocket |

### V5 File Handling

| ID | L | Wymaganie (skrót) | Status | Uzasadnienie / dowód |
|---|---|---|---|---|
| V5.1.1 | 2 | the documentation defines the permitted file types, expected file extensions, and maximum size (including unpa… | poprawione w 7a | typy i limity: import CSV/XLSX ≤ 10 MB, ≤ 20 000 wierszy, XLSX ≤ 1000 plików i 200 MB po rozpakowaniu; logo PNG/JPG ≤ 2 MB |
| V5.2.1 | 1 | the application will only accept files of a size which it can process without causing a loss of performance or… | poprawione w 7a | limity rozmiaru w aplikacji (7a) i w Caddy |
| V5.2.2 | 1 | when the application accepts a file, either on its own or within an archive such as a zip file, it checks if t… | poprawione w 7a | import: rozszerzenie + parser; logo: sygnatura PNG/JPG (7a) |
| V5.2.3 | 2 | the application checks compressed files (e.g., zip, gz, docx, odt) against maximum allowed uncompressed size a… | poprawione w 7a | XLSX sprawdzany przed rozpakowaniem (liczba plików, rozmiar, współczynnik kompresji) |
| V5.3.1 | 1 | files uploaded or generated by untrusted input and stored in a public folder, are not executed as server-side … | spełnione | pliki w magazynie (S3/dysk) poza katalogiem serwowanym; nigdy nie wykonywane |
| V5.3.2 | 1 | when the application creates file paths for file operations, instead of user-submitted filenames, it uses inte… | poprawione w 7a | klucze plików generowane przez serwer (check_key); KRYTYCZNE: serwowanie frontendu wydawało dowolny plik serwera przez /..%2f..%2f – poprawione w 7a, test regresji |
| V5.4.1 | 2 | the application validates or ignores user-submitted filenames, including in a JSON, JSONP, or URL parameter an… | spełnione | nazwy w Content-Disposition generowane z numeru oferty/projektu i oczyszczane |
| V5.4.2 | 2 | file names served (e.g., in HTTP response header fields or email attachments) are encoded or sanitized (e.g., … | spełnione | nazwy w Content-Disposition generowane z numeru oferty/projektu i oczyszczane |
| V5.4.3 | 2 | files obtained from untrusted sources are scanned by antivirus scanners to prevent serving of known malicious … | nie dotyczy | aplikacja nie przechowuje plików od użytkowników do pobrania przez innych (poza logo PNG/JPG sprawdzanym sygnaturą) |

### V6 Authentication

| ID | L | Wymaganie (skrót) | Status | Uzasadnienie / dowód |
|---|---|---|---|---|
| V6.1.1 | 1 | application documentation defines how controls such as rate limiting, anti-automation, and adaptive response, … | poprawione w 7a | limity logowania 5/min konto, 20/min IP, MFA – opisane w SECURITY_PLAN (uzupełnione w 7a) |
| V6.1.2 | 2 | a list of context-specific words is documented in order to prevent their use in passwords. The list could incl… | poprawione w 7a | lista słów kontekstowych app/data/context_words.txt sprawdzana przy ustawianiu hasła (7a) |
| V6.1.3 | 2 | Verify that, if the application includes multiple authentication pathways, these are all documented together w… | spełnione | jedna ścieżka logowania (hasło + TOTP); Bearer tylko w APP_ENV=test |
| V6.2.1 | 1 | user set passwords are at least 8 characters in length although a minimum of 15 characters is strongly recomme… | spełnione | minimum 12 znaków |
| V6.2.2 | 1 | users can change their password. | spełnione | zmiana hasła z podaniem obecnego |
| V6.2.3 | 1 | password change functionality requires the user's current and new password. | spełnione | zmiana hasła z podaniem obecnego |
| V6.2.4 | 1 | passwords submitted during account registration or password change are checked against an available set of, at… | poprawione w 7a | lista ponad 10 000 najczęstszych haseł ≥ 12 znaków (wcześniej 54) – 7a |
| V6.2.5 | 1 | passwords of any composition can be used, without rules limiting the type of characters permitted. There must … | częściowo | wymagamy liter i cyfr/znaków (U-5, etap 4a) – ASVS 5.0 zaleca brak reguł składu; do decyzji, czy zostawić |
| V6.2.6 | 1 | password input fields use type=password to mask the entry. Applications may allow the user to temporarily view… | spełnione | pola type=password, wklejanie i menedżery haseł dozwolone |
| V6.2.7 | 1 | "paste" functionality, browser password helpers, and external password managers are permitted. | spełnione | pola type=password, wklejanie i menedżery haseł dozwolone |
| V6.2.8 | 1 | the application verifies the user's password exactly as received from the user, without any modifications such… | poprawione w 7a | bcrypt obcinał / odrzucał hasła > 72 bajtów (błąd 500); teraz bcrypt(SHA-256) – całe hasło do 256 znaków (7a) |
| V6.2.9 | 2 | passwords of at least 64 characters are permitted. | poprawione w 7a | bcrypt obcinał / odrzucał hasła > 72 bajtów (błąd 500); teraz bcrypt(SHA-256) – całe hasło do 256 znaków (7a) |
| V6.2.10 | 2 | a user's password stays valid until it is discovered to be compromised or the user rotates it. The application… | spełnione | brak wymuszania okresowej zmiany |
| V6.2.11 | 2 | the documented list of context specific words is used to prevent easy to guess passwords being created. | poprawione w 7a | lista słów kontekstowych app/data/context_words.txt sprawdzana przy ustawianiu hasła (7a) |
| V6.2.12 | 2 | passwords submitted during account registration or password changes are checked against a set of breached pass… | brak – plan | brak sprawdzania w bazie wycieków (np. HIBP k-anonymity) – wymaga zgody na usługę zewnętrzną; propozycja na 7b |
| V6.3.1 | 1 | controls to prevent attacks such as credential stuffing and password brute force are implemented according to … | spełnione | limity prób logowania i MFA (etap 4a, 7a) |
| V6.3.2 | 1 | default user accounts (e.g., "root", "admin", or "sa") are not present in the application or are disabled. | spełnione | brak kont domyślnych; Admin12345 wymusza zmianę i jest zablokowane jako nowe hasło (E1-05) |
| V6.3.3 | 2 | either a multi-factor authentication mechanism or a combination of single-factor authentication mechanisms, mu… | częściowo | MFA obowiązkowe dla Właściciela i Administratora; firma może wymagać od wszystkich (J-2). Kosztorysant/Pracownik bez MFA, jeśli firma nie włączy |
| V6.3.4 | 2 | Verify that, if the application includes multiple authentication pathways, there are no undocumented pathways … | spełnione | jedna ścieżka logowania (hasło + TOTP); Bearer tylko w APP_ENV=test |
| V6.4.1 | 1 | system generated initial passwords or activation codes are securely randomly generated, follow the existing pa… | częściowo | hasło startowe losowe i wymusza zmianę przy pierwszym logowaniu; nie wygasa samo po czasie – do 4b (zaproszenia e-mail z ważnością) |
| V6.4.2 | 1 | password hints or knowledge-based authentication (so-called "secret questions") are not present. | spełnione | brak pytań pomocniczych |
| V6.4.3 | 2 | a secure process for resetting a forgotten password is implemented, that does not bypass any enabled multi-fac… | nie dotyczy | brak samodzielnego resetu hasła do 4b (reset przez administratora/operatora); reset nie wyłącza MFA |
| V6.4.4 | 2 | if a multi-factor authentication factor is lost, evidence of identity proofing is performed at the same level … | częściowo | reset MFA przez Właściciela (osoba znana w firmie) lub operatora poleceniem – procedura weryfikacji tożsamości opisana w DEPLOYMENT_GUIDE |
| V6.5.1 | 2 | lookup secrets, out-of-band authentication requests or codes, and time-based one-time passwords (TOTPs) are on… | spełnione | TOTP: ten sam krok nie przechodzi drugi raz (totp_last_step); kod zapasowy jednorazowy |
| V6.5.2 | 2 | Verify that, when being stored in the application's backend, lookup secrets with less than 112 bits of entropy… | poprawione w 7a | kody zapasowe (~50 bitów) przechowywane jako bcrypt z solą (7a; wcześniej HMAC) |
| V6.5.3 | 2 | lookup secrets, out-of-band authentication code, and time-based one-time password seeds, are generated using a… | spełnione | secrets (CSPRNG) dla sekretu TOTP i kodów |
| V6.5.4 | 2 | lookup secrets and out-of-band authentication codes have a minimum of 20 bits of entropy (typically 4 random a… | spełnione | kody zapasowe 10 znaków z 31 (~50 bitów) |
| V6.5.5 | 2 | out-of-band authentication requests, codes, or tokens, as well as time-based one-time passwords (TOTPs) have a… | spełnione | TOTP 30 s, tolerancja ±1 krok; sesja po haśle czeka na kod najwyżej 10 min |
| V6.6.1 | 2 | authentication mechanisms using the Public Switched Telephone Network (PSTN) to deliver One-time Passwords (OT… | nie dotyczy | brak SMS/e-mail jako drugiego składnika |
| V6.6.2 | 2 | out-of-band authentication requests, codes, or tokens are bound to the original authentication request for whi… | nie dotyczy | brak SMS/e-mail jako drugiego składnika |
| V6.6.3 | 2 | a code based out-of-band authentication mechanism is protected against brute force attacks by using rate limit… | nie dotyczy | brak SMS/e-mail jako drugiego składnika |
| V6.8.1 | 2 | Verify that, if the application supports multiple identity providers (IdPs), the user's identity cannot be spo… | nie dotyczy | brak zewnętrznych dostawców tożsamości |
| V6.8.2 | 2 | the presence and integrity of digital signatures on authentication assertions (for example on JWTs or SAML ass… | nie dotyczy | brak zewnętrznych dostawców tożsamości |
| V6.8.3 | 2 | SAML assertions are uniquely processed and used only once within the validity period to prevent replay attacks… | nie dotyczy | brak zewnętrznych dostawców tożsamości |
| V6.8.4 | 2 | Verify that, if an application uses a separate Identity Provider (IdP) and expects specific authentication str… | nie dotyczy | brak zewnętrznych dostawców tożsamości |

### V7 Session Management

| ID | L | Wymaganie (skrót) | Status | Uzasadnienie / dowód |
|---|---|---|---|---|
| V7.1.1 | 2 | the user's session inactivity timeout and absolute maximum session lifetime are documented, are appropriate in… | poprawione w 7a | sesja maks. 12 h (TOKEN_HOURS), bezczynność 120 min (SESSION_IDLE_MINUTES, 7a) – opisane w SECURITY_PLAN |
| V7.1.2 | 2 | the documentation defines how many concurrent (parallel) sessions are allowed for one account as well as the i… | spełnione | dowolna liczba sesji równoległych; użytkownik widzi je i kończy (7a) |
| V7.1.3 | 2 | all systems that create and manage user sessions as part of a federated identity management ecosystem (such as… | nie dotyczy | brak SSO |
| V7.2.1 | 1 | the application performs all session token verification using a trusted, backend service. | spełnione | losowy token referencyjny (32 bajty), w bazie tylko SHA-256; weryfikacja na serwerze |
| V7.2.2 | 1 | the application uses either self-contained or reference tokens that are dynamically generated for session mana… | spełnione | losowy token referencyjny (32 bajty), w bazie tylko SHA-256; weryfikacja na serwerze |
| V7.2.3 | 1 | if reference tokens are used to represent user sessions, they are unique and generated using a cryptographical… | spełnione | losowy token referencyjny (32 bajty), w bazie tylko SHA-256; weryfikacja na serwerze |
| V7.2.4 | 1 | the application generates a new session token on user authentication, including re-authentication, and termina… | spełnione | nowa sesja po logowaniu i po kodzie MFA (sesja „po haśle” usuwana) |
| V7.3.1 | 2 | there is an inactivity timeout such that re-authentication is enforced according to risk analysis and document… | poprawione w 7a | limit bezczynności 120 min (7a) |
| V7.3.2 | 2 | there is an absolute maximum session lifetime such that re-authentication is enforced according to risk analys… | spełnione | limit bezwzględny 12 h |
| V7.4.1 | 1 | when session termination is triggered (such as logout or expiration), the application disallows any further us… | spełnione | wylogowanie usuwa sesję w bazie |
| V7.4.2 | 1 | the application terminates all active sessions when a user account is disabled or deleted (such as an employee… | spełnione | dezaktywacja/usunięcie członka i konta kończy sesje |
| V7.4.3 | 2 | the application gives the option to terminate all other active sessions after a successful change or removal o… | spełnione | zmiana hasła kończy wszystkie sesje; włączenie MFA kończy pozostałe |
| V7.4.4 | 2 | all pages that require authentication have easy and visible access to logout functionality. | spełnione | przycisk Wyloguj w nagłówku każdej strony |
| V7.4.5 | 2 | application administrators are able to terminate active sessions for an individual user or for all users. | częściowo | administrator kończy sesje osoby przez dezaktywację/zmianę roli; operator – wszystkie; brak osobnego przycisku „wyloguj tę osobę” |
| V7.5.1 | 2 | the application requires full re-authentication before allowing modifications to sensitive account attributes … | częściowo | zmiana hasła i MFA wymagają hasła; zmiana e-maila – tylko administrator, bez ponownego uwierzytelnienia (do 4b) |
| V7.5.2 | 2 | users are able to view and (having authenticated again with at least one factor) terminate any or all currentl… | poprawione w 7a | lista aktywnych sesji i zakończenie wybranej po podaniu hasła (7a) |
| V7.6.1 | 2 | session lifetime and termination between Relying Parties (RPs) and Identity Providers (IdPs) behave as documen… | nie dotyczy | brak SSO |
| V7.6.2 | 2 | creation of a session requires either the user's consent or an explicit action, preventing the creation of new… | spełnione | sesja powstaje tylko po logowaniu |

### V8 Authorization

| ID | L | Wymaganie (skrót) | Status | Uzasadnienie / dowód |
|---|---|---|---|---|
| V8.1.1 | 1 | authorization documentation defines rules for restricting function-level and data-specific access based on con… | spełnione | macierz ról (TENANCY_AND_AUTH, EMPLOYEE_ROLE_SECURITY_SPEC) – także pola kosztowe dla Pracownika |
| V8.1.2 | 2 | authorization documentation defines rules for field-level access restrictions (both read and write) based on c… | spełnione | macierz ról (TENANCY_AND_AUTH, EMPLOYEE_ROLE_SECURITY_SPEC) – także pola kosztowe dla Pracownika |
| V8.2.1 | 1 | the application ensures that function-level access is restricted to consumers with explicit permissions. | spełnione | require(perm) na każdej trasie; test macierzy wszystkich tras × ról (test_permissions.py) |
| V8.2.2 | 1 | the application ensures that data-specific access is restricted to consumers with explicit permissions to spec… | spełnione | RLS + filtr firmy; testy izolacji generowane z OpenAPI (test_isolation_routes.py) |
| V8.2.3 | 2 | the application ensures that field-level access is restricted to consumers with explicit permissions to specif… | spełnione | Pracownik: lista dozwolonych pól (allowlist JSON) – koszty i ceny zakupu odcinane na serwerze |
| V8.3.1 | 1 | the application enforces authorization rules at a trusted service layer and doesn't rely on controls that an u… | spełnione | autoryzacja w backendzie i w bazie (RLS); ukrycie w UI nie jest zabezpieczeniem |
| V8.4.1 | 2 | multi-tenant applications use cross-tenant controls to ensure consumer operations will never affect tenants wi… | spełnione | RLS + FORCE, rola aplikacji NOBYPASSRLS, testy na PostgreSQL+RLS w CI |

### V9 Self-contained Tokens

| ID | L | Wymaganie (skrót) | Status | Uzasadnienie / dowód |
|---|---|---|---|---|
| V9.1.1 | 1 | self-contained tokens are validated using their digital signature or MAC to protect against tampering before a… | nie dotyczy | brak tokenów samodzielnych (JWT) – sesje referencyjne w bazie |
| V9.1.2 | 1 | only algorithms on an allowlist can be used to create and verify self-contained tokens, for a given context. T… | nie dotyczy | brak tokenów samodzielnych (JWT) – sesje referencyjne w bazie |
| V9.1.3 | 1 | key material that is used to validate self-contained tokens is from trusted pre-configured sources for the tok… | nie dotyczy | brak tokenów samodzielnych (JWT) – sesje referencyjne w bazie |
| V9.2.1 | 1 | Verify that, if a validity time span is present in the token data, the token and its content are accepted only… | nie dotyczy | brak tokenów samodzielnych (JWT) – sesje referencyjne w bazie |
| V9.2.2 | 2 | the service receiving a token validates the token to be the correct type and is meant for the intended purpose… | nie dotyczy | brak tokenów samodzielnych (JWT) – sesje referencyjne w bazie |
| V9.2.3 | 2 | the service only accepts tokens which are intended for use with that service (audience). For JWTs, this can be… | nie dotyczy | brak tokenów samodzielnych (JWT) – sesje referencyjne w bazie |
| V9.2.4 | 2 | Verify that, if a token issuer uses the same private key for issuing tokens to different audiences, the issued… | nie dotyczy | brak tokenów samodzielnych (JWT) – sesje referencyjne w bazie |

### V10 OAuth and OIDC

| ID | L | Wymaganie (skrót) | Status | Uzasadnienie / dowód |
|---|---|---|---|---|
| V10.1.1 | 2 | tokens are only sent to components that strictly need them. For example, when using a backend-for-frontend pat… | nie dotyczy | brak OAuth/OIDC |
| V10.1.2 | 2 | the client only accepts values from the authorization server (such as the authorization code or ID Token) if t… | nie dotyczy | brak OAuth/OIDC |
| V10.2.1 | 2 | Verify that, if the code flow is used, the OAuth client has protection against browser-based request forgery a… | nie dotyczy | brak OAuth/OIDC |
| V10.2.2 | 2 | Verify that, if the OAuth client can interact with more than one authorization server, it has a defense agains… | nie dotyczy | brak OAuth/OIDC |
| V10.3.1 | 2 | the resource server only accepts access tokens that are intended for use with that service (audience). The aud… | nie dotyczy | brak OAuth/OIDC |
| V10.3.2 | 2 | the resource server enforces authorization decisions based on claims from the access token that define delegat… | nie dotyczy | brak OAuth/OIDC |
| V10.3.3 | 2 | if an access control decision requires identifying a unique user from an access token (JWT or related token in… | nie dotyczy | brak OAuth/OIDC |
| V10.3.4 | 2 | Verify that, if the resource server requires specific authentication strength, methods, or recentness, it veri… | nie dotyczy | brak OAuth/OIDC |
| V10.4.1 | 1 | the authorization server validates redirect URIs based on a client-specific allowlist of pre-registered URIs u… | nie dotyczy | brak OAuth/OIDC |
| V10.4.2 | 1 | Verify that, if the authorization server returns the authorization code in the authorization response, it can … | nie dotyczy | brak OAuth/OIDC |
| V10.4.3 | 1 | the authorization code is short-lived. The maximum lifetime can be up to 10 minutes for L1 and L2 applications… | nie dotyczy | brak OAuth/OIDC |
| V10.4.4 | 1 | for a given client, the authorization server only allows the usage of grants that this client needs to use. No… | nie dotyczy | brak OAuth/OIDC |
| V10.4.5 | 1 | the authorization server mitigates refresh token replay attacks for public clients, preferably using sender-co… | nie dotyczy | brak OAuth/OIDC |
| V10.4.6 | 2 | Verify that, if the code grant is used, the authorization server mitigates authorization code interception att… | nie dotyczy | brak OAuth/OIDC |
| V10.4.7 | 2 | if the authorization server supports unauthenticated dynamic client registration, it mitigates the risk of mal… | nie dotyczy | brak OAuth/OIDC |
| V10.4.8 | 2 | refresh tokens have an absolute expiration, including if sliding refresh token expiration is applied. | nie dotyczy | brak OAuth/OIDC |
| V10.4.9 | 2 | refresh tokens and reference access tokens can be revoked by an authorized user using the authorization server… | nie dotyczy | brak OAuth/OIDC |
| V10.4.10 | 2 | confidential client is authenticated for client-to-authorized server backchannel requests such as token reques… | nie dotyczy | brak OAuth/OIDC |
| V10.4.11 | 2 | the authorization server configuration only assigns the required scopes to the OAuth client. | nie dotyczy | brak OAuth/OIDC |
| V10.5.1 | 2 | the client (as the relying party) mitigates ID Token replay attacks. For example, by ensuring that the 'nonce'… | nie dotyczy | brak OAuth/OIDC |
| V10.5.2 | 2 | the client uniquely identifies the user from ID Token claims, usually the 'sub' claim, which cannot be reassig… | nie dotyczy | brak OAuth/OIDC |
| V10.5.3 | 2 | the client rejects attempts by a malicious authorization server to impersonate another authorization server th… | nie dotyczy | brak OAuth/OIDC |
| V10.5.4 | 2 | the client validates that the ID Token is intended to be used for that client (audience) by checking that the … | nie dotyczy | brak OAuth/OIDC |
| V10.5.5 | 2 | Verify that, when using OIDC back-channel logout, the relying party mitigates denial of service through forced… | nie dotyczy | brak OAuth/OIDC |
| V10.6.1 | 2 | the OpenID Provider only allows values 'code', 'ciba', 'id_token', or 'id_token code' for response mode. Note … | nie dotyczy | brak OAuth/OIDC |
| V10.6.2 | 2 | the OpenID Provider mitigates denial of service through forced logout. By obtaining explicit confirmation from… | nie dotyczy | brak OAuth/OIDC |
| V10.7.1 | 2 | the authorization server ensures that the user consents to each authorization request. If the identity of the … | nie dotyczy | brak OAuth/OIDC |
| V10.7.2 | 2 | when the authorization server prompts for user consent, it presents sufficient and clear information about wha… | nie dotyczy | brak OAuth/OIDC |
| V10.7.3 | 2 | the user can review, modify, and revoke consents which the user has granted through the authorization server. | nie dotyczy | brak OAuth/OIDC |

### V11 Cryptography

| ID | L | Wymaganie (skrót) | Status | Uzasadnienie / dowód |
|---|---|---|---|---|
| V11.1.1 | 2 | there is a documented policy for management of cryptographic keys and a cryptographic key lifecycle that follo… | poprawione w 7a | spis kluczy i algorytmów + zasady rotacji w tym dokumencie (§4) – 7a |
| V11.1.2 | 2 | a cryptographic inventory is performed, maintained, regularly updated, and includes all cryptographic keys, al… | poprawione w 7a | spis kluczy i algorytmów + zasady rotacji w tym dokumencie (§4) – 7a |
| V11.2.1 | 2 | industry-validated implementations (including libraries and hardware-accelerated implementations) are used for… | spełnione | biblioteki: cryptography (AES-GCM, HKDF), bcrypt, hashlib/hmac, libsodium w WAL-G |
| V11.2.2 | 2 | the application is designed with crypto agility such that random number, authenticated encryption, MAC, or has… | spełnione | szyfrogram sekretu TOTP ma prefiks wersji (v1:), skróty haseł prefiks schematu – możliwa wymiana algorytmu |
| V11.2.3 | 2 | all cryptographic primitives utilize a minimum of 128-bits of security based on the algorithm, key size, and c… | spełnione | AES-256-GCM, HMAC-SHA256, SHA-256, bcrypt; TLS przez Caddy |
| V11.3.1 | 1 | insecure block modes (e.g., ECB) and weak padding schemes (e.g., PKCS#1 v1.5) are not used. | spełnione | tylko AES-GCM (szyfrowanie uwierzytelnione) |
| V11.3.2 | 1 | only approved ciphers and modes such as AES with GCM are used. | spełnione | tylko AES-GCM (szyfrowanie uwierzytelnione) |
| V11.3.3 | 2 | encrypted data is protected against unauthorized modification preferably by using an approved authenticated en… | spełnione | tylko AES-GCM (szyfrowanie uwierzytelnione) |
| V11.4.1 | 1 | only approved hash functions are used for general cryptographic use cases, including digital signatures, HMAC,… | spełnione | SHA-256/HMAC-SHA256; SHA-1 tylko w TOTP (wymóg RFC 6238 dla zgodności z aplikacjami – dopuszczone w HOTP/TOTP) |
| V11.4.2 | 2 | passwords are stored using an approved, computationally intensive, key derivation function (also known as a "p… | spełnione | bcrypt (koszt 12) – z SHA-256 przed bcrypt od 7a |
| V11.4.3 | 2 | hash functions used in digital signatures, as part of data authentication or data integrity are collision resi… | spełnione | SHA-256/HMAC-SHA256; SHA-1 tylko w TOTP (wymóg RFC 6238 dla zgodności z aplikacjami – dopuszczone w HOTP/TOTP) |
| V11.4.4 | 2 | the application uses approved key derivation functions with key stretching parameters when deriving secret key… | nie dotyczy | klucze nie są wyprowadzane z haseł (HKDF z SECRET_KEY) |
| V11.5.1 | 2 | all random numbers and strings which are intended to be non-guessable must be generated using a cryptographica… | spełnione | secrets.token_urlsafe / secrets.choice |
| V11.6.1 | 2 | only approved cryptographic algorithms and modes of operation are used for key generation and seeding, and dig… | nie dotyczy | brak podpisów cyfrowych i generowania kluczy asymetrycznych w aplikacji |

### V12 Secure Communication

| ID | L | Wymaganie (skrót) | Status | Uzasadnienie / dowód |
|---|---|---|---|---|
| V12.1.1 | 1 | only the latest recommended versions of the TLS protocol are enabled, such as TLS 1.2 and TLS 1.3. The latest … | spełnione | Caddy: TLS 1.2/1.3, nowoczesne szyfry domyślnie; skan TLS na stagingu w 7b (E7-06b) |
| V12.1.2 | 2 | only recommended cipher suites are enabled, with the strongest cipher suites set as preferred. L3 applications… | spełnione | Caddy: TLS 1.2/1.3, nowoczesne szyfry domyślnie; skan TLS na stagingu w 7b (E7-06b) |
| V12.1.3 | 2 | the application validates that mTLS client certificates are trusted before using the certificate identity for … | nie dotyczy | brak mTLS |
| V12.2.1 | 1 | TLS is used for all connectivity between a client and external facing, HTTP-based services, and does not fall … | spełnione | HTTPS z certyfikatem Let's Encrypt (Caddy); sprawdzenie w 6b/7b |
| V12.2.2 | 1 | external facing services use publicly trusted TLS certificates. | spełnione | HTTPS z certyfikatem Let's Encrypt (Caddy); sprawdzenie w 6b/7b |
| V12.3.1 | 2 | an encrypted protocol such as TLS is used for all inbound and outbound connections to and from the application… | spełnione | połączenia wychodzące: S3 i Sentry po HTTPS z weryfikacją certyfikatu (boto3, sentry-sdk) |
| V12.3.2 | 2 | TLS clients validate certificates received before communicating with a TLS server. | spełnione | połączenia wychodzące: S3 i Sentry po HTTPS z weryfikacją certyfikatu (boto3, sentry-sdk) |
| V12.3.3 | 2 | TLS or another appropriate transport encryption mechanism used for all connectivity between internal, HTTP-bas… | częściowo | Caddy → aplikacja → baza w prywatnej sieci Docker na jednym serwerze bez TLS (akceptowane dla jednego VPS, D-01); przy rozdzieleniu serwerów – TLS |
| V12.3.4 | 2 | TLS connections between internal services use trusted certificates. Where internally generated or self-signed … | częściowo | Caddy → aplikacja → baza w prywatnej sieci Docker na jednym serwerze bez TLS (akceptowane dla jednego VPS, D-01); przy rozdzieleniu serwerów – TLS |

### V13 Configuration

| ID | L | Wymaganie (skrót) | Status | Uzasadnienie / dowód |
|---|---|---|---|---|
| V13.1.1 | 2 | all communication needs for the application are documented. This must include external services which the appl… | poprawione w 7a | lista usług zewnętrznych: podprzetwarzający w docs/legal/PODPRZETWARZAJACY.md (7a) |
| V13.2.1 | 2 | communications between backend application components that don't support the application's standard user sessi… | spełnione | baza: rola aplikacji tylko DML, bez BYPASSRLS; migracje osobną rolą właściciela schematu |
| V13.2.2 | 2 | communications between backend application components, including local or operating system services, APIs, mid… | spełnione | baza: rola aplikacji tylko DML, bez BYPASSRLS; migracje osobną rolą właściciela schematu |
| V13.2.3 | 2 | if a credential has to be used for service authentication, the credential being used by the consumer is not a … | spełnione | hasła baz i kluczy generowane przy wdrożeniu (env.example bez wartości); compose odmawia startu bez nich |
| V13.2.4 | 2 | an allowlist is used to define the external resources or systems with which the application is permitted to co… | częściowo | połączenia wychodzące tylko do skonfigurowanych adresów (S3, Sentry, heartbeat), brak filtra ruchu wychodzącego na poziomie serwera – zapora VPS w 6b |
| V13.2.5 | 2 | the web or application server is configured with an allowlist of resources or systems to which the server can … | częściowo | połączenia wychodzące tylko do skonfigurowanych adresów (S3, Sentry, heartbeat), brak filtra ruchu wychodzącego na poziomie serwera – zapora VPS w 6b |
| V13.3.1 | 2 | a secrets management solution, such as a key vault, is used to securely create, store, control access to, and … | częściowo | sekrety w pliku .env na serwerze (uprawnienia 600), poza repozytorium; brak menedżera sekretów – adekwatne do jednego VPS, ponowna ocena przy skalowaniu |
| V13.3.2 | 2 | access to secret assets adheres to the principle of least privilege. | spełnione | każdy kontener dostaje tylko potrzebne zmienne (compose) |
| V13.4.1 | 1 | the application is deployed either without any source control metadata, including the .git or .svn folders, or… | spełnione | obraz bez .git (.dockerignore) |
| V13.4.2 | 2 | debug modes are disabled for all components in production environments to prevent exposure of debugging featur… | spełnione | APP_ENV=production: brak debug, ścisłe sprawdzenia przy starcie |
| V13.4.3 | 2 | web servers do not expose directory listings to clients unless explicitly intended. | spełnione | brak listowania katalogów (StaticFiles bez html listing, Caddy bez file_server browse) |
| V13.4.4 | 2 | using the HTTP TRACE method is not supported in production environments, to avoid potential information leakag… | spełnione | TRACE → 405 (FastAPI obsługuje tylko zdefiniowane metody) |
| V13.4.5 | 2 | documentation (such as for internal APIs) and monitoring endpoints are not exposed unless explicitly intended. | poprawione w 7a | /docs, /redoc, /openapi.json wyłączone w produkcji (7a); /api/health i /api/ready bez danych |

### V14 Data Protection

| ID | L | Wymaganie (skrót) | Status | Uzasadnienie / dowód |
|---|---|---|---|---|
| V14.1.1 | 2 | all sensitive data created and processed by the application has been identified and classified into protection… | poprawione w 7a | klasyfikacja danych w docs/legal/SRODKI_ART32.md (dane osobowe klientów firm, dane kont, ceny i marże jako tajemnica firmy) |
| V14.1.2 | 2 | all sensitive data protection levels have a documented set of protection requirements. This must include (but … | poprawione w 7a | klasyfikacja danych w docs/legal/SRODKI_ART32.md (dane osobowe klientów firm, dane kont, ceny i marże jako tajemnica firmy) |
| V14.2.1 | 1 | sensitive data is only sent to the server in the HTTP message body or header fields, and that the URL and quer… | spełnione | dane wrażliwe tylko w treści/nagłówkach; w adresach tylko identyfikatory |
| V14.2.2 | 2 | the application prevents sensitive data from being cached in server components, such as load balancers and app… | poprawione w 7a | Cache-Control: no-store na /api (7a); Caddy nie buforuje |
| V14.2.3 | 2 | defined sensitive data is not sent to untrusted parties (e.g., user trackers) to prevent unwanted collection o… | spełnione | brak skryptów śledzących; Sentry z wyłączonym zbieraniem danych osobowych (send_default_pii=False, scrub) |
| V14.2.4 | 2 | controls around sensitive data related to encryption, integrity verification, retention, how the data is to be… | poprawione w 7a | retencja (J-5), anonimizacja (J-3), szyfrowanie kopii (WAL-G libsodium), dostęp wg ról – 7a |
| V14.3.1 | 1 | authenticated data is cleared from client storage, such as the browser DOM, after the client or session is ter… | poprawione w 7a | Clear-Site-Data przy wylogowaniu (7a); stan aplikacji w pamięci React |
| V14.3.2 | 2 | the application sets sufficient anti-caching HTTP response header fields (i.e., Cache-Control: no-store) so th… | poprawione w 7a | Cache-Control: no-store na /api (7a) |
| V14.3.3 | 2 | data stored in browser storage (such as localStorage, sessionStorage, IndexedDB, or cookies) does not contain … | spełnione | localStorage: tylko motyw kolorów (test App.test.tsx sprawdza brak tokenu) |

### V15 Secure Coding and Architecture

| ID | L | Wymaganie (skrót) | Status | Uzasadnienie / dowód |
|---|---|---|---|---|
| V15.1.1 | 1 | application documentation defines risk based remediation time frames for 3rd party component versions with vul… | częściowo | pip-audit i npm audit w CI przerywają przy podatnościach; brak spisanych terminów aktualizacji – propozycja: krytyczne 7 dni, wysokie 30 dni (do zatwierdzenia) |
| V15.1.2 | 2 | an inventory catalog, such as software bill of materials (SBOM), is maintained of all third-party libraries in… | częściowo | przypięte wersje w requirements.txt i package-lock.json; brak SBOM w formacie CycloneDX – do dodania w CI (7b) |
| V15.1.3 | 2 | the application documentation identifies functionality which is time-consuming or resource-demanding. This mus… | poprawione w 7a | operacje ciężkie (PDF, XLSX, import, eksport, kopia) mają osobny niższy limit (7a) |
| V15.2.1 | 1 | the application only contains components which have not breached the documented update and remediation time fr… | spełnione | CI nie przechodzi z podatnymi zależnościami (pip-audit, npm audit) |
| V15.2.2 | 2 | the application has implemented defenses against loss of availability due to functionality which is time-consu… | poprawione w 7a | operacje ciężkie (PDF, XLSX, import, eksport, kopia) mają osobny niższy limit (7a) |
| V15.2.3 | 2 | the production environment only includes functionality that is required for the application to function, and d… | spełnione | obraz produkcyjny bez narzędzi testowych (requirements-dev.txt osobno), bez /docs |
| V15.3.1 | 1 | the application only returns the required subset of fields from a data object. For example, it should not retu… | spełnione | jawne schematy wyjściowe; SECRET_FIELDS (hasła, sekrety TOTP) nigdy nie zwracane; testy wycieku pól |
| V15.3.2 | 2 | where the application backend makes calls to external URLs, it is configured to not follow redirects unless it… | spełnione | wyjścia (S3, Sentry, heartbeat) – adresy z konfiguracji; urllib heartbeat bez danych |
| V15.3.3 | 2 | the application has countermeasures to protect against mass assignment attacks by limiting allowed fields per … | spełnione | Pydantic: tylko zadeklarowane pola; tenant_id, id, role nie są przyjmowane z ciała tam, gdzie nie powinny |
| V15.3.4 | 2 | all proxying and middleware components transfer the user's original IP address correctly using trusted data fi… | spełnione | IP z X-Forwarded-For ustawianego przez Caddy (nadpisuje wartość klienta) |
| V15.3.5 | 2 | the application explicitly ensures that variables are of the correct type and performs strict equality and com… | spełnione | typy wymuszane przez Pydantic; TypeScript strict |
| V15.3.6 | 2 | JavaScript code is written in a way that prevents prototype pollution, for example, by using Set() or Map() in… | spełnione | brak scalania obiektów z danymi od użytkownika po stronie przeglądarki |
| V15.3.7 | 2 | the application has defenses against HTTP parameter pollution attacks, particularly if the application framewo… | spełnione | FastAPI rozróżnia źródło parametru (ścieżka, zapytanie, ciało) |

### V16 Security Logging and Error Handling

| ID | L | Wymaganie (skrót) | Status | Uzasadnienie / dowód |
|---|---|---|---|---|
| V16.1.1 | 2 | an inventory exists documenting the logging performed at each layer of the application's technology stack, wha… | poprawione w 7a | spis dzienników: §5 tego dokumentu (7a) |
| V16.2.1 | 2 | each log entry includes necessary metadata (such as when, where, who, what) that would allow for a detailed in… | poprawione w 7a | dziennik: kto, kiedy (UTC), co, obiekt, IP i przeglądarka (7a) |
| V16.2.2 | 2 | time sources for all logging components are synchronized, and that timestamps in security event metadata use U… | spełnione | znaczniki czasu UTC (UTCDateTime), serwer z NTP |
| V16.2.3 | 2 | the application only stores or broadcasts logs to the files and services that are documented in the log invent… | spełnione | logi JSON na stdout (Docker) + audit_log w bazie + Sentry; format JSON |
| V16.2.4 | 2 | logs can be read and correlated by the log processor that is in use, preferably by using a common logging form… | spełnione | logi JSON na stdout (Docker) + audit_log w bazie + Sentry; format JSON |
| V16.2.5 | 2 | when logging sensitive data, the application enforces logging based on the data's protection level. For exampl… | spełnione | bez haseł, tokenów, kodów; Sentry scrub; anonimizacja usuwa dane klienta z dziennika |
| V16.3.1 | 2 | all authentication operations are logged, including successful and unsuccessful attempts. Additional metadata,… | poprawione w 7a | logowanie udane/nieudane, MFA (udane, błędne, kod zapasowy) z IP – 7a |
| V16.3.2 | 2 | failed authorization attempts are logged. For L3, this must include logging all authorization decisions, inclu… | częściowo | odmowy 403 w logu aplikacji (JSON, z identyfikatorem żądania), nie w audit_log |
| V16.3.3 | 2 | the application logs the security events that are defined in the documentation and also logs attempts to bypas… | częściowo | zdarzenia z dokumentacji logowane; próby obejścia walidacji (422) tylko w logu aplikacji |
| V16.3.4 | 2 | the application logs unexpected errors and security control failures such as backend TLS failures. | spełnione | nieoczekiwane błędy → Sentry + log JSON |
| V16.4.1 | 2 | all logging components appropriately encode data to prevent log injection. | spełnione | logi JSON (kodowanie znaków), brak wstawiania surowych danych do linii |
| V16.4.2 | 2 | logs are protected from unauthorized access and cannot be modified. | częściowo | audit_log izolowany RLS per firma i bez API do zmian; rola aplikacji ma jednak UPDATE/DELETE (potrzebne do anonimizacji J-3 i retencji J-5). Plan 7b: te operacje przez funkcję SECURITY DEFINER, odebranie UPDATE/DELETE roli aplikacji |
| V16.4.3 | 2 | logs are securely transmitted to a logically separate system for analysis, detection, alerting, and escalation… | częściowo | Sentry (zewnętrzny) dla błędów; logi zdarzeń bezpieczeństwa tylko w bazie aplikacji – zewnętrzne przechowywanie logów w 7b/6b |
| V16.5.1 | 2 | a generic message is returned to the consumer when an unexpected or security-sensitive error occurs, ensuring … | poprawione w 7a | błędy bazy na nietypowych danych dawały 500 (skan ZAP) – teraz 422 z ogólnym komunikatem (7a); ogólny komunikat 500 z identyfikatorem żądania; szczegóły tylko w logach |
| V16.5.2 | 2 | the application continues to operate securely when external resource access fails, for example, by using patte… | spełnione | brak S3 → 503 z komunikatem, transakcja wycofana; /api/ready zgłasza awarię |
| V16.5.3 | 2 | the application fails gracefully and securely, including when an exception occurs, preventing fail-open condit… | spełnione | brak S3 → 503 z komunikatem, transakcja wycofana; /api/ready zgłasza awarię |

### V17 WebRTC

| ID | L | Wymaganie (skrót) | Status | Uzasadnienie / dowód |
|---|---|---|---|---|
| V17.1.1 | 2 | the Traversal Using Relays around NAT (TURN) service only allows access to IP addresses that are not reserved … | nie dotyczy | brak WebRTC |
| V17.2.1 | 2 | the key for the Datagram Transport Layer Security (DTLS) certificate is managed and protected based on the doc… | nie dotyczy | brak WebRTC |
| V17.2.2 | 2 | the media server is configured to use and support approved Datagram Transport Layer Security (DTLS) cipher sui… | nie dotyczy | brak WebRTC |
| V17.2.3 | 2 | Secure Real-time Transport Protocol (SRTP) authentication is checked at the media server to prevent Real-time … | nie dotyczy | brak WebRTC |
| V17.2.4 | 2 | the media server is able to continue processing incoming media traffic when encountering malformed Secure Real… | nie dotyczy | brak WebRTC |
| V17.3.1 | 2 | the signaling server is able to continue processing legitimate incoming signaling messages during a flood atta… | nie dotyczy | brak WebRTC |
| V17.3.2 | 2 | the signaling server is able to continue processing legitimate signaling messages when encountering malformed … | nie dotyczy | brak WebRTC |

## 4. Spis kluczy i algorytmów (V11.1)

| Klucz / sekret | Gdzie | Algorytm | Rotacja |
|---|---|---|---|
| SECRET_KEY | .env serwera | HKDF-SHA256 → klucz AES-256-GCM sekretów TOTP | zmiana unieważnia zaszyfrowane sekrety TOTP – wymaga ponownej konfiguracji MFA przez użytkowników; przy podejrzeniu wycieku |
| Tokeny sesji | cookie + SHA-256 w bazie | 32 bajty CSPRNG | co logowanie; maks. 12 h |
| Hasła | baza | bcrypt(SHA-256), koszt 12 | przez użytkownika |
| Kody zapasowe MFA | baza | bcrypt, koszt 10 | nowe przez użytkownika |
| Hasła ról bazy (owner, wyceny_app) | .env | SCRAM-SHA-256 (PostgreSQL) | przy zmianie administratora / podejrzeniu wycieku |
| Klucze S3 (dokumenty, kopie) | .env | HTTPS + podpis AWS SigV4 | co 12 miesięcy |
| WALG_LIBSODIUM_KEY | .env + sejf offline | szyfrowanie kopii (libsodium) | bez rotacji (stare kopie wymagają starego klucza) – kopia klucza poza serwerem obowiązkowa |
| Certyfikat TLS | Caddy | Let's Encrypt (ECDSA) | automatycznie co ~60 dni |
| SENTRY_DSN | .env | – (identyfikator projektu) | przy wycieku |

## 5. Spis dzienników (V16.1)

| Dziennik | Zawartość | Gdzie | Przechowywanie |
|---|---|---|---|
| audit_log (baza) | logowania udane/nieudane, MFA, zmiany ról i członków, zmiany danych, eksporty, pobrania ofert, RODO, usuwanie firmy/konta; kto, kiedy (UTC), IP, przeglądarka | PostgreSQL, RLS per firma | 24 miesiące (J-5), potem usuwane przez retencję |
| Log aplikacji (JSON) | żądania (metoda, ścieżka, status, czas, id żądania), błędy, odmowy 403/401 | stdout kontenera → Docker (rotacja) | wg rotacji Dockera (do ustawienia w 6b) |
| Sentry EU | nieoczekiwane wyjątki bez danych osobowych | Sentry (UE) | 90 dni (plan Sentry) |
| Dziennik operatora | usunięcie firmy (purge), retencja – liczby, bez danych osobowych | stdout poleceń, log kontenera ops | jak log aplikacji |
| Log Caddy | dostęp HTTP | stdout kontenera | wg rotacji Dockera |
