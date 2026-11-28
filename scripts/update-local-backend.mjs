import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { randomBytes, createHash } from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { parseEnv } from "node:util";

const root = fileURLToPath(new URL("../", import.meta.url));
let backupDirectory;

function docker(args, options = {}) {
  return execFileSync("docker", args, {
    cwd: root,
    encoding: "utf8",
    maxBuffer: 128 * 1024 * 1024,
    windowsHide: true,
    ...options,
  });
}

function inspect(container) {
  return JSON.parse(docker(["inspect", container]))[0];
}

function containerEnvironment(container) {
  return Object.fromEntries(container.Config.Env.map((entry) => {
    const separator = entry.indexOf("=");
    return [entry.slice(0, separator), entry.slice(separator + 1)];
  }));
}

function check(condition, message) {
  if (!condition) throw new Error(message);
}

// Solo devuelve un resumen; nunca imprime nombres, hashes de PIN ni credenciales.
const databaseSummaryScript = `
import hashlib,json,os,psycopg
with psycopg.connect(os.environ["DATABASE_URL"].replace("postgresql+psycopg://","postgresql://",1)) as connection:
    revision = connection.execute("SELECT version_num FROM alembic_version").fetchone()[0]
    rows = connection.execute("SELECT id::text,name,role,pin_hash,pin_lookup,status,permissions,created_at::text,updated_at::text FROM employees ORDER BY id").fetchall()
    duplicates = connection.execute("SELECT count(*) FROM (SELECT 1 FROM employees GROUP BY lower(trim(name)) HAVING count(*) > 1) AS duplicates").fetchone()[0]
    digest = hashlib.sha256(json.dumps(rows,sort_keys=True,default=str).encode()).hexdigest()
    print(json.dumps({"revision":revision,"employees":len(rows),"duplicateGroups":duplicates,"employeeDataSha256":digest}))
`;

function databaseSummary(api) {
  return JSON.parse(docker(["exec", api, "python", "-c", databaseSummaryScript]));
}

function sourceFiles(directory) {
  return fs.readdirSync(directory, { withFileTypes: true }).flatMap((entry) => {
    const absolute = path.join(directory, entry.name);
    if (entry.isDirectory()) return entry.name === "__pycache__" ? [] : sourceFiles(absolute);
    return entry.isFile() ? [absolute] : [];
  });
}

function verifySource(api) {
  const backend = path.join(root, "backend");
  const files = [
    ...sourceFiles(path.join(backend, "app")),
    ...sourceFiles(path.join(backend, "alembic")),
    path.join(backend, "alembic.ini"),
    path.join(backend, "requirements.txt"),
  ];
  const relativeFiles = files.map((file) => path.relative(backend, file).split(path.sep).join("/"));
  const script = "import hashlib,json,pathlib,sys; print(json.dumps({p:hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest() for p in json.loads(sys.argv[1])}))";
  const remote = JSON.parse(docker(["exec", api, "python", "-c", script, JSON.stringify(relativeFiles)]));
  for (let index = 0; index < files.length; index++) {
    const local = createHash("sha256").update(fs.readFileSync(files[index])).digest("hex");
    check(remote[relativeFiles[index]] === local, `El contenedor difiere del archivo ${relativeFiles[index]}.`);
  }
  return files.length;
}

async function main() {
  const envFile = path.join(root, ".env");
  const originalEnv = fs.readFileSync(envFile, "utf8");
  const env = parseEnv(originalEnv);
  const project = env.COMPOSE_PROJECT_NAME || path.basename(path.resolve(root)).toLowerCase();
  // Selecciona solo los servicios activos de este proyecto, sin evaluar Compose
  // antes de que SETUP_SECRET esté definido.
  function serviceId(service) {
    const ids = docker(["ps", "--filter", `label=com.docker.compose.project=${project}`,
      "--filter", `label=com.docker.compose.service=${service}`, "--format", "{{.ID}}"])
      .trim().split(/\s+/).filter(Boolean);
    check(ids.length === 1, `Se esperaba un contenedor activo de ${service} para ${project}.`);
    return ids[0];
  }

  const api = serviceId("api");
  const database = serviceId("database");
  const liveApi = containerEnvironment(inspect(api));
  const liveDatabase = containerEnvironment(inspect(database));
  for (const key of ["JWT_SECRET", "PIN_LOOKUP_SECRET"]) {
    check(Boolean(env[key]) && env[key].length >= 32, `${key} debe tener al menos 32 caracteres en .env.`);
    check(env[key] === liveApi[key], `${key} difiere del servicio activo; no se cambiará automáticamente.`);
  }
  check(Boolean(env.POSTGRES_PASSWORD), "Falta POSTGRES_PASSWORD en .env.");
  check(env.POSTGRES_PASSWORD === liveDatabase.POSTGRES_PASSWORD,
    "La contraseña PostgreSQL difiere del contenedor activo; no se cambiará automáticamente.");
  check((env.POSTGRES_DB || "restaurante_pos") === liveDatabase.POSTGRES_DB, "POSTGRES_DB difiere del servicio activo.");
  check((env.POSTGRES_USER || "restaurante") === liveDatabase.POSTGRES_USER, "POSTGRES_USER difiere del servicio activo.");
  check(env.JWT_SECRET !== env.PIN_LOOKUP_SECRET, "JWT_SECRET y PIN_LOOKUP_SECRET deben ser independientes.");
  check(!env.SETUP_SECRET || env.SETUP_SECRET.length >= 32, "SETUP_SECRET existe pero tiene menos de 32 caracteres.");
  if (env.SETUP_SECRET) check(![env.JWT_SECRET, env.PIN_LOOKUP_SECRET].includes(env.SETUP_SECRET), "SETUP_SECRET debe ser independiente.");

  const before = databaseSummary(api);
  check(before.duplicateGroups === 0, "Hay nombres duplicados; resolverlos antes de migrar.");
  const stamp = new Date().toISOString().replace(/[-:.]/g, "");
  backupDirectory = path.join(root, ".backups", `backend-${stamp}`);
  fs.mkdirSync(backupDirectory, { recursive: true });
  const backupFile = path.join(backupDirectory, "database.dump");
  const dump = docker(["exec", database, "sh", "-c",
    'exec pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --format=custom --no-owner --no-acl'],
    { encoding: null });
  check(dump.length > 0, "El respaldo PostgreSQL está vacío.");
  fs.writeFileSync(backupFile, dump, { flag: "wx" });
  docker(["exec", "-i", database, "pg_restore", "--list"], { input: dump });
  fs.writeFileSync(path.join(backupDirectory, "before.json"), JSON.stringify(before, null, 2) + "\n");
  console.log(`Respaldo creado y catálogo validado: ${backupFile}`);

  if (!env.SETUP_SECRET) {
    const newline = originalEnv.includes("\r\n") ? "\r\n" : "\n";
    const entry = `SETUP_SECRET=${randomBytes(48).toString("base64url")}`;
    const updated = /^SETUP_SECRET\s*=/m.test(originalEnv)
      ? originalEnv.replace(/^SETUP_SECRET\s*=.*$/m, entry)
      : originalEnv + (originalEnv.endsWith("\n") ? "" : newline) + entry + newline;
    fs.writeFileSync(envFile, updated, "utf8");
    console.log("SETUP_SECRET añadido al .env existente; las demás credenciales se conservaron.");
  }

  docker(["compose", "config", "--quiet"]);
  docker(["compose", "build", "api"], { stdio: "inherit" });
  docker(["compose", "up", "-d", "--no-deps", "--force-recreate", "--wait", "--wait-timeout", "90", "api"], { stdio: "inherit" });
  const updatedApi = serviceId("api");
  check(serviceId("database") === database, "El contenedor PostgreSQL cambió inesperadamente.");
  const sourceCount = verifySource(updatedApi);
  const after = databaseSummary(updatedApi);
  const expectedRevision = docker(["exec", updatedApi, "python", "-c",
    'from alembic.config import Config; from alembic.script import ScriptDirectory; print(ScriptDirectory.from_config(Config("alembic.ini")).get_current_head())']).trim();
  check(after.revision === expectedRevision, "La base no alcanzó la última migración de la imagen.");
  assert.equal(after.employees, before.employees, "Cambió el número de empleados.");
  assert.equal(after.employeeDataSha256, before.employeeDataSha256, "Los datos previos de empleados difieren tras migrar.");
  const apiInspection = inspect(updatedApi);
  const bindings = apiInspection.HostConfig.PortBindings?.["8000/tcp"];
  check(bindings?.length === 1 && bindings[0].HostIp === "127.0.0.1", "La API no está restringida a localhost.");
  check(apiInspection.State.Health?.Status === "healthy", "La API no está saludable.");
  const health = await fetch("http://127.0.0.1:8000/health", { signal: AbortSignal.timeout(5000) });
  check(health.ok && (await health.json()).status === "ok", "La comprobación HTTP de la API falló.");
  fs.writeFileSync(path.join(backupDirectory, "after.json"), JSON.stringify(after, null, 2) + "\n");
  console.log(`Actualización verificada: ${sourceCount} archivos coinciden; migración ${after.revision}; ${after.employees} empleados preservados; API saludable en 127.0.0.1:8000.`);
}

main().catch((error) => {
  console.error(`Actualización detenida: ${error.message}`);
  if (backupDirectory) console.error(`El respaldo se conserva en ${backupDirectory}. No se revierte la base automáticamente.`);
  process.exitCode = 1;
});
