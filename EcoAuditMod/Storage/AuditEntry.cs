using System;
using LiteDB;

namespace EcoAuditMod.Storage
{
    public class AuditEntry
    {
        [BsonId]
        public long Id { get; set; }

        public DateTime Timestamp { get; set; }

        public string EventType { get; set; }

        public int? PlayerId { get; set; }
        public string PlayerName { get; set; }

        public string TargetType { get; set; }
        public string TargetName { get; set; }

        public int? Quantity { get; set; }

        public string Tool { get; set; }

        public string WorldObject { get; set; }

        public string Details { get; set; }

        public double? X { get; set; }
        public double? Y { get; set; }
        public double? Z { get; set; }

        public string Extra { get; set; }
    }
}
