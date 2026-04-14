using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Threading;
using LiteDB;
using Newtonsoft.Json;

namespace EcoAuditMod.Storage
{
    public sealed class AuditStore
    {
        public static readonly AuditStore Instance = new AuditStore();

        private static readonly string DbPath = Path.Combine("Mods", "UserCode", "EcoAuditMod", "audit.db");
        private static readonly string ArchiveDir = Path.Combine("Mods", "UserCode", "EcoAuditMod", "archives");
        private const int RetentionDays = 7;

        private readonly ConcurrentQueue<AuditEntry> queue = new();
        private readonly object dbLock = new();
        private LiteDatabase db;
        private ILiteCollection<AuditEntry> col;
        private Thread writerThread;
        private CancellationTokenSource cts;
        private Timer maintenanceTimer;
        private long totalWritten;
        private long droppedErrors;
        private long nextId = 1;
        private long totalArchived;

        private AuditStore() { }

        public void Start()
        {
            if (this.db != null) return;

            var dir = Path.GetDirectoryName(DbPath);
            if (!string.IsNullOrEmpty(dir) && !Directory.Exists(dir))
                Directory.CreateDirectory(dir);

            // Direct mode (pas "shared"): LiteDB en Shared a un bug de mutex quand
            // plusieurs threads frappent la meme instance. On serialise avec un lock.
            this.db = new LiteDatabase($"Filename={DbPath};Connection=direct");
            this.col = this.db.GetCollection<AuditEntry>("events");
            this.col.EnsureIndex(x => x.Timestamp);
            this.col.EnsureIndex(x => x.EventType);
            this.col.EnsureIndex(x => x.PlayerName);
            this.col.EnsureIndex(x => x.TargetType);

            try
            {
                var last = this.col.Query().OrderByDescending(e => e.Id).Limit(1).FirstOrDefault();
                if (last != null) this.nextId = last.Id + 1;
            }
            catch { }

            this.cts = new CancellationTokenSource();
            this.writerThread = new Thread(this.WriterLoop) { IsBackground = true, Name = "EcoAuditMod-Writer" };
            this.writerThread.Start();

            // Maintenance: archive un jour > 7j toutes les heures. Premier run dans 5 min.
            this.maintenanceTimer = new Timer(_ => this.RunMaintenance(), null,
                TimeSpan.FromMinutes(5), TimeSpan.FromHours(1));
        }

        public void Stop()
        {
            try { this.maintenanceTimer?.Dispose(); } catch { }
            try { this.cts?.Cancel(); } catch { }
            try { this.writerThread?.Join(2000); } catch { }
            this.Flush();
            try { this.db?.Dispose(); } catch { }
            this.db = null;
        }

        public void Enqueue(AuditEntry e)
        {
            if (e == null) return;
            e.Timestamp = DateTime.UtcNow;
            this.queue.Enqueue(e);
        }

        public string GetStatus()
        {
            return $"events: {Interlocked.Read(ref this.totalWritten)} written, {this.queue.Count} queued, {Interlocked.Read(ref this.droppedErrors)} errors, {Interlocked.Read(ref this.totalArchived)} archived";
        }

        public IEnumerable<AuditEntry> Query(
            string eventType,
            string playerName,
            string targetType,
            DateTime? from,
            DateTime? to,
            int limit,
            int offset,
            string tool = null,
            string worldObject = null,
            int? qtyMin = null,
            int? qtyMax = null,
            double? xMin = null, double? xMax = null,
            double? yMin = null, double? yMax = null,
            double? zMin = null, double? zMax = null,
            string detailsContains = null,
            string extraContains = null)
        {
            if (this.col == null) return System.Linq.Enumerable.Empty<AuditEntry>();
            if (limit <= 0) limit = 100;
            if (limit > 5000) limit = 5000;
            if (offset < 0) offset = 0;

            lock (this.dbLock)
            {
                try
                {
                    var q = this.col.Query();

                    if (!string.IsNullOrEmpty(eventType)) q = q.Where(x => x.EventType == eventType);
                    if (!string.IsNullOrEmpty(playerName)) q = q.Where(x => x.PlayerName == playerName);
                    if (!string.IsNullOrEmpty(targetType)) q = q.Where(x => x.TargetType == targetType);
                    if (!string.IsNullOrEmpty(tool)) q = q.Where(x => x.Tool == tool);
                    if (!string.IsNullOrEmpty(worldObject)) q = q.Where(x => x.WorldObject == worldObject);

                    if (from.HasValue) q = q.Where(x => x.Timestamp >= from.Value);
                    if (to.HasValue) q = q.Where(x => x.Timestamp <= to.Value);

                    if (qtyMin.HasValue) q = q.Where(x => x.Quantity != null && x.Quantity >= qtyMin.Value);
                    if (qtyMax.HasValue) q = q.Where(x => x.Quantity != null && x.Quantity <= qtyMax.Value);

                    if (xMin.HasValue) q = q.Where(x => x.X != null && x.X >= xMin.Value);
                    if (xMax.HasValue) q = q.Where(x => x.X != null && x.X <= xMax.Value);
                    if (yMin.HasValue) q = q.Where(x => x.Y != null && x.Y >= yMin.Value);
                    if (yMax.HasValue) q = q.Where(x => x.Y != null && x.Y <= yMax.Value);
                    if (zMin.HasValue) q = q.Where(x => x.Z != null && x.Z >= zMin.Value);
                    if (zMax.HasValue) q = q.Where(x => x.Z != null && x.Z <= zMax.Value);

                    if (!string.IsNullOrEmpty(detailsContains)) q = q.Where(x => x.Details != null && x.Details.Contains(detailsContains));
                    if (!string.IsNullOrEmpty(extraContains))   q = q.Where(x => x.Extra != null && x.Extra.Contains(extraContains));

                    return q.OrderByDescending(x => x.Timestamp).Offset(offset).Limit(limit).ToList();
                }
                catch
                {
                    return System.Linq.Enumerable.Empty<AuditEntry>();
                }
            }
        }

        // Valeurs distinctes pour remplir les menus deroulants de l'UI.
        public List<string> DistinctValues(string field)
        {
            if (this.col == null) return new List<string>();
            lock (this.dbLock)
            {
                try
                {
                    var all = this.col.FindAll();
                    var set = new HashSet<string>(StringComparer.Ordinal);
                    foreach (var e in all)
                    {
                        string v = field switch
                        {
                            "event_type" => e.EventType,
                            "player_name" => e.PlayerName,
                            "target_type" => e.TargetType,
                            "tool" => e.Tool,
                            "world_object" => e.WorldObject,
                            _ => null,
                        };
                        if (!string.IsNullOrEmpty(v)) set.Add(v);
                    }
                    var list = set.ToList();
                    list.Sort(StringComparer.OrdinalIgnoreCase);
                    return list;
                }
                catch
                {
                    return new List<string>();
                }
            }
        }

        public Dictionary<string, long> CountByField(string field)
        {
            if (this.col == null) return new Dictionary<string, long>();
            lock (this.dbLock)
            {
                try
                {
                    var all = this.col.FindAll();
                    var result = new Dictionary<string, long>();
                    foreach (var e in all)
                    {
                        string key = field switch
                        {
                            "event_type" => e.EventType,
                            "player_name" => e.PlayerName,
                            "target_type" => e.TargetType,
                            _ => null
                        };
                        if (string.IsNullOrEmpty(key)) continue;
                        result.TryGetValue(key, out var c);
                        result[key] = c + 1;
                    }
                    return result;
                }
                catch
                {
                    return new Dictionary<string, long>();
                }
            }
        }

        public long TotalCount()
        {
            if (this.col == null) return 0;
            lock (this.dbLock)
            {
                try { return this.col.LongCount(); }
                catch { return 0; }
            }
        }

        private void WriterLoop()
        {
            var batch = new List<AuditEntry>(256);
            var token = this.cts.Token;
            while (!token.IsCancellationRequested)
            {
                batch.Clear();
                while (batch.Count < 500 && this.queue.TryDequeue(out var e))
                    batch.Add(e);

                if (batch.Count > 0)
                {
                    this.WriteBatch(batch);
                }
                else
                {
                    try { Thread.Sleep(750); } catch { break; }
                }
            }
        }

        private void Flush()
        {
            var batch = new List<AuditEntry>(256);
            while (this.queue.TryDequeue(out var e)) batch.Add(e);
            if (batch.Count > 0) this.WriteBatch(batch);
        }

        private void WriteBatch(List<AuditEntry> batch)
        {
            foreach (var e in batch)
                e.Id = Interlocked.Increment(ref this.nextId);
            lock (this.dbLock)
            {
                try
                {
                    this.col.InsertBulk(batch);
                    Interlocked.Add(ref this.totalWritten, batch.Count);
                }
                catch
                {
                    Interlocked.Add(ref this.droppedErrors, batch.Count);
                }
            }
        }

        // --------------------- Maintenance / retention ---------------------

        private void RunMaintenance()
        {
            if (this.col == null) return;
            lock (this.dbLock)
            {
                try
                {
                    var cutoffDate = DateTime.UtcNow.Date.AddDays(-RetentionDays);
                    var oldest = this.col.Query().OrderBy(e => e.Timestamp).Limit(1).FirstOrDefault();
                    if (oldest == null) return;

                    var day = oldest.Timestamp.Date;
                    if (day >= cutoffDate) return;

                    this.ArchiveDayLocked(day);
                }
                catch { }
            }
        }

        // Suppose que le caller tient deja dbLock.
        private void ArchiveDayLocked(DateTime day)
        {
            var nextDay = day.AddDays(1);
            var events = this.col.Find(e => e.Timestamp >= day && e.Timestamp < nextDay).ToList();
            if (events.Count == 0) return;

            if (!Directory.Exists(ArchiveDir))
                Directory.CreateDirectory(ArchiveDir);

            var path = Path.Combine(ArchiveDir, $"audit_{day:yyyy-MM-dd}.jsonl.gz");
            using (var fs = new FileStream(path, File.Exists(path) ? FileMode.Append : FileMode.Create, FileAccess.Write))
            using (var gz = new GZipStream(fs, CompressionLevel.Optimal))
            using (var sw = new StreamWriter(gz))
            {
                foreach (var e in events)
                    sw.WriteLine(JsonConvert.SerializeObject(e));
            }

            var ids = events.Select(e => e.Id).ToList();
            foreach (var id in ids)
            {
                try { this.col.Delete(id); } catch { }
            }
            Interlocked.Add(ref this.totalArchived, events.Count);
        }

        public IEnumerable<string> ListArchives()
        {
            if (!Directory.Exists(ArchiveDir)) yield break;
            foreach (var f in Directory.GetFiles(ArchiveDir, "audit_*.jsonl.gz").OrderBy(x => x))
                yield return Path.GetFileName(f);
        }
    }
}
