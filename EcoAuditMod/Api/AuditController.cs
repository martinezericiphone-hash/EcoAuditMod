using System;
using System.Collections.Generic;
using System.Linq;
using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.Mvc;
using EcoAuditMod.Storage;

namespace EcoAuditMod.Api
{
    [Route("api/audit")]
    [ApiController]
    [AllowAnonymous]
    [TypeFilter(typeof(CorsFilter))]
    public class AuditController : ControllerBase
    {
        [HttpGet("status")]
        public IActionResult GetStatus()
        {
            return Ok(new
            {
                online = true,
                total_events = AuditStore.Instance.TotalCount(),
                writer = AuditStore.Instance.GetStatus(),
                server_time = DateTime.UtcNow.ToString("o")
            });
        }

        [HttpGet("events")]
        public IActionResult GetEvents(
            [FromQuery(Name = "type")] string type = null,
            [FromQuery(Name = "player")] string player = null,
            [FromQuery(Name = "target")] string target = null,
            [FromQuery(Name = "tool")] string tool = null,
            [FromQuery(Name = "object")] string worldObject = null,
            [FromQuery(Name = "from")] string from = null,
            [FromQuery(Name = "to")] string to = null,
            [FromQuery(Name = "qty_min")] int? qtyMin = null,
            [FromQuery(Name = "qty_max")] int? qtyMax = null,
            [FromQuery(Name = "x_min")] double? xMin = null,
            [FromQuery(Name = "x_max")] double? xMax = null,
            [FromQuery(Name = "y_min")] double? yMin = null,
            [FromQuery(Name = "y_max")] double? yMax = null,
            [FromQuery(Name = "z_min")] double? zMin = null,
            [FromQuery(Name = "z_max")] double? zMax = null,
            [FromQuery(Name = "details")] string detailsContains = null,
            [FromQuery(Name = "extra")] string extraContains = null,
            [FromQuery(Name = "limit")] int limit = 100,
            [FromQuery(Name = "offset")] int offset = 0)
        {
            DateTime? fromDt = ParseDate(from);
            DateTime? toDt = ParseDate(to);

            var results = AuditStore.Instance.Query(
                eventType: type,
                playerName: player,
                targetType: target,
                from: fromDt,
                to: toDt,
                limit: limit,
                offset: offset,
                tool: tool,
                worldObject: worldObject,
                qtyMin: qtyMin,
                qtyMax: qtyMax,
                xMin: xMin, xMax: xMax,
                yMin: yMin, yMax: yMax,
                zMin: zMin, zMax: zMax,
                detailsContains: detailsContains,
                extraContains: extraContains
            );

            return Ok(new
            {
                events = results.Select(Project).ToList(),
                limit,
                offset,
                filters = new
                {
                    type, player, target, tool, @object = worldObject,
                    from, to,
                    qty_min = qtyMin, qty_max = qtyMax,
                    x_min = xMin, x_max = xMax, y_min = yMin, y_max = yMax, z_min = zMin, z_max = zMax,
                    details = detailsContains, extra = extraContains,
                },
                server_time = DateTime.UtcNow.ToString("o")
            });
        }

        [HttpGet("distinct/{field}")]
        public IActionResult GetDistinct(string field)
        {
            var allowed = new[] { "event_type", "player_name", "target_type", "tool", "world_object" };
            if (!allowed.Contains(field))
                return BadRequest(new { success = false, error = "Champ non supporte", allowed });
            return Ok(new { field, values = AuditStore.Instance.DistinctValues(field) });
        }

        [HttpGet("players/{name}/timeline")]
        public IActionResult GetPlayerTimeline(string name, [FromQuery] int limit = 200, [FromQuery] int offset = 0)
        {
            if (string.IsNullOrEmpty(name))
                return BadRequest(new { success = false, error = "Nom de joueur manquant" });

            var results = AuditStore.Instance.Query(
                eventType: null,
                playerName: name,
                targetType: null,
                from: null,
                to: null,
                limit: limit,
                offset: offset
            );

            return Ok(new
            {
                player = name,
                events = results.Select(Project).ToList(),
                limit,
                offset
            });
        }

        [HttpGet("stats/by-type")]
        public IActionResult StatsByType()
        {
            return Ok(AuditStore.Instance.CountByField("event_type"));
        }

        [HttpGet("stats/by-player")]
        public IActionResult StatsByPlayer()
        {
            return Ok(AuditStore.Instance.CountByField("player_name"));
        }

        [HttpGet("stats/by-target")]
        public IActionResult StatsByTarget()
        {
            return Ok(AuditStore.Instance.CountByField("target_type"));
        }

        private static DateTime? ParseDate(string s)
        {
            if (string.IsNullOrWhiteSpace(s)) return null;
            if (DateTime.TryParse(s, System.Globalization.CultureInfo.InvariantCulture,
                System.Globalization.DateTimeStyles.AssumeUniversal | System.Globalization.DateTimeStyles.AdjustToUniversal,
                out var dt))
                return dt;
            return null;
        }

        private static object Project(AuditEntry e)
        {
            return new
            {
                id = e.Id,
                timestamp = e.Timestamp.ToString("o"),
                type = e.EventType,
                player_id = e.PlayerId.HasValue ? (object)e.PlayerId.Value : null,
                player = e.PlayerName,
                target_type = e.TargetType,
                target_name = e.TargetName,
                quantity = e.Quantity.HasValue ? (object)e.Quantity.Value : null,
                tool = e.Tool,
                world_object = e.WorldObject,
                details = e.Details,
                location = (e.X.HasValue || e.Y.HasValue || e.Z.HasValue)
                    ? (object)new
                    {
                        x = e.X.HasValue ? (object)e.X.Value : null,
                        y = e.Y.HasValue ? (object)e.Y.Value : null,
                        z = e.Z.HasValue ? (object)e.Z.Value : null,
                    }
                    : null,
                extra = e.Extra
            };
        }
    }
}
