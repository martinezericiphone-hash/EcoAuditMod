using System;
using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.Numerics;
using System.Reflection;
using System.Text;
using Eco.Core.Utils;
using Eco.Gameplay.Aliases;
using Eco.Gameplay.GameActions;
using Eco.Gameplay.Players;
using Eco.Gameplay.Property;
using Eco.Shared.Math;
using EcoAuditMod.Storage;

namespace EcoAuditMod.Events
{
    /// <summary>
    /// Observer global branche sur ActionUtil.Listeners. Recoit chaque GameAction effectuee
    /// sur le serveur (craft, storage, mine, pickup, eat, etc.) et les journalise avec prefix
    /// "action." + nom de la classe du GameAction. Utilise la reflection pour extraire Citizen
    /// et autres champs sans coupler le mod aux types GameAction concrets.
    /// </summary>
    internal sealed class AuditActionListener : IGameActionAware
    {
        // Filtre desactive: loggue TOUT GameAction. Ajouter des noms ici pour exclure du bruit.
        private static readonly HashSet<string> IgnoredTypeNames = new HashSet<string>(StringComparer.OrdinalIgnoreCase)
        {
        };

        public LazyResult ShouldOverrideAuth(IAlias alias, IOwned property, GameAction action)
            => LazyResult.FailedNoMessage;

        public void ActionPerformed(GameAction action)
        {
            if (action == null) return;

            var typeName = action.GetType().Name;
            if (IgnoredTypeNames.Count > 0 && IgnoredTypeNames.Contains(typeName)) return;

            var entry = new AuditEntry
            {
                EventType = "action." + typeName
            };

            TryFillCommonFields(action, entry);
            AuditStore.Instance.Enqueue(entry);
        }

        // Noms deja promus en colonnes typees OU bruit technique: exclus du dump Extra.
        private static readonly HashSet<string> ExtractedNames = new(StringComparer.OrdinalIgnoreCase)
        {
            // Joueur
            "Citizen", "User", "Actor", "Player", "PlayerUser",
            // Position
            "Position", "Location", "WorldPos", "WorldPosition", "BlockPosition",
            "Pos", "TargetPosition", "ActionLocation",
            // Item / cible
            "ItemType", "ItemUsed", "Item", "ItemName", "ItemDisplayName",
            // Outil
            "ToolType", "ToolUsed", "Tool",
            // Quantite
            "NumberOfItems", "Quantity", "Count", "Amount", "NumItems",
            "ItemsMoved", "ChangeInItemCount", "OrderCount",
            // WorldObject
            "WorldObject", "WorldObjectItem",
            // Details promus
            "ActionType", "DroppedOrPickedUp", "PlacedOrPickedUp", "Species",
            "DamagedOrDestroyed", "CraftedItem", "LaborAdded", "BlockForm",
            "ContributionType", "TargetInventory",
            // Bruit technique sans valeur d'enquete
            "SettlementScopes", "Time", "StatType", "DryRun", "ControllerID",
            "AuthIgnored", "SyncObject", "OverrideHierarchyActionsToConsumer",
            "IsVehicle", "PlotPosList", "AccessNeeded", "SecondsPassed",
            "SkillLevelNeeded", "ChopperUserID", "DestroyedByBlock",
            "CaloriesToConsume",
            // Descriptions (souvent texte long)
            "MarkedUpName", "DescriptionText", "ActionDescription",
            "Description",
        };

        private static void TryFillCommonFields(GameAction action, AuditEntry entry)
        {
            var t = action.GetType();

            // --- Joueur --------------------------------------------------------
            var userObj = GetFirstMember(t, action, "Citizen", "User", "Actor", "Player", "PlayerUser");
            if (userObj is User user)
            {
                entry.PlayerId = user.Id;
                entry.PlayerName = user.Name;
                try
                {
                    var p = user.Position;
                    entry.X = p.X; entry.Y = p.Y; entry.Z = p.Z;
                }
                catch { }
            }
            else if (userObj != null)
            {
                entry.PlayerName = userObj.ToString();
            }

            // --- Position sur l'action (ecrase celle du joueur si presente) ---
            var posObj = GetFirstMember(t, action, "ActionLocation", "Position", "Location", "WorldPos", "WorldPosition", "BlockPosition", "Pos", "TargetPosition");
            if (posObj != null)
            {
                var (x, y, z) = ExtractXYZ(posObj);
                if (x.HasValue) entry.X = x;
                if (y.HasValue) entry.Y = y;
                if (z.HasValue) entry.Z = z;
            }

            // --- Outil ---------------------------------------------------------
            var toolObj = GetFirstMember(t, action, "ToolUsed", "Tool", "ToolType");
            if (toolObj is Type tty) entry.Tool = tty.Name;
            else if (toolObj != null) entry.Tool = toolObj.GetType().Name;

            // --- Cible / item --------------------------------------------------
            var itemTypeObj = GetFirstMember(t, action, "ItemType", "ItemUsed", "Item");
            if (itemTypeObj is Type tt) entry.TargetType = tt.Name;
            else if (itemTypeObj != null) entry.TargetType = itemTypeObj.GetType().Name;

            var itemNameObj = GetFirstMember(t, action, "ItemName", "ItemDisplayName");
            if (itemNameObj != null) entry.TargetName = itemNameObj.ToString();

            // --- Quantite (absolue: ItemsMoved si present, sinon OrderCount, sinon les autres)
            var qtyObj = GetFirstMember(t, action, "ItemsMoved", "OrderCount", "NumberOfItems", "Quantity", "Count", "Amount", "NumItems", "ChangeInItemCount");
            if (qtyObj != null && int.TryParse(qtyObj.ToString(), NumberStyles.Any, CultureInfo.InvariantCulture, out var q))
                entry.Quantity = q;

            // --- WorldObject (prefere l'item = nom du type en clair) -----------
            var woItem = GetFirstMember(t, action, "WorldObjectItem");
            var woObj = GetFirstMember(t, action, "WorldObject");
            if (woItem != null) entry.WorldObject = StripMarkup(woItem.ToString());
            else if (woObj != null) entry.WorldObject = StripMarkup(woObj.ToString());

            // --- Details: resume humain des champs semantiques ----------------
            entry.Details = BuildDetails(t, action);

            // --- Dump des autres champs dans Extra -----------------------------
            entry.Extra = BuildExtraDump(t, action);
        }

        private static string BuildDetails(Type t, object action)
        {
            var parts = new List<string>();

            var actionType = GetFirstMember(t, action, "ActionType");
            if (actionType != null) parts.Add(actionType.ToString());

            var droppedOrPickedUp = GetFirstMember(t, action, "DroppedOrPickedUp", "PlacedOrPickedUp");
            if (droppedOrPickedUp != null) parts.Add(droppedOrPickedUp.ToString());

            var blockForm = GetFirstMember(t, action, "BlockForm");
            if (blockForm != null) parts.Add(blockForm.ToString());

            var species = GetFirstMember(t, action, "Species");
            if (species != null)
                parts.Add("Species=" + (species is Type sty ? sty.Name : species.ToString()));

            var damagedOrDestroyed = GetFirstMember(t, action, "DamagedOrDestroyed");
            if (damagedOrDestroyed != null) parts.Add(damagedOrDestroyed.ToString());

            var craftedItem = GetFirstMember(t, action, "CraftedItem");
            if (craftedItem != null) parts.Add("Craft=" + StripMarkup(craftedItem.ToString()));

            var laborAdded = GetFirstMember(t, action, "LaborAdded");
            if (laborAdded != null) parts.Add("Labor=" + laborAdded);

            var contribution = GetFirstMember(t, action, "ContributionType");
            if (contribution != null) parts.Add(contribution.ToString());

            var targetInv = GetFirstMember(t, action, "TargetInventory");
            if (targetInv != null)
                parts.Add("Into=" + (targetInv is Type tity ? tity.Name : targetInv.GetType().Name));

            return parts.Count == 0 ? null : string.Join(" · ", parts);
        }

        private static string StripMarkup(string s)
        {
            if (string.IsNullOrEmpty(s)) return s;
            // Vire les tags Eco <link=...><icon...>...</>
            if (s.IndexOf('<') < 0) return s.Trim();
            var sb = new StringBuilder(s.Length);
            bool inTag = false;
            foreach (var c in s)
            {
                if (c == '<') inTag = true;
                else if (c == '>') inTag = false;
                else if (!inTag) sb.Append(c);
            }
            return sb.ToString().Trim();
        }

        private static string BuildExtraDump(Type t, object instance)
        {
            var sb = new StringBuilder(256);
            var first = true;
            var flags = BindingFlags.Public | BindingFlags.Instance | BindingFlags.FlattenHierarchy;

            foreach (var prop in t.GetProperties(flags))
            {
                if (ExtractedNames.Contains(prop.Name)) continue;
                if (prop.GetIndexParameters().Length > 0) continue;
                try
                {
                    var v = prop.GetValue(instance);
                    var s = FormatValue(v);
                    if (s == null) continue;
                    if (!first) sb.Append(" · ");
                    sb.Append(prop.Name).Append('=').Append(s);
                    first = false;
                    if (sb.Length > 400) break;
                }
                catch { }
            }

            foreach (var field in t.GetFields(flags))
            {
                if (ExtractedNames.Contains(field.Name)) continue;
                try
                {
                    var v = field.GetValue(instance);
                    var s = FormatValue(v);
                    if (s == null) continue;
                    if (!first) sb.Append(" · ");
                    sb.Append(field.Name).Append('=').Append(s);
                    first = false;
                    if (sb.Length > 400) break;
                }
                catch { }
            }

            return sb.Length == 0 ? null : Truncate(sb.ToString(), 450);
        }

        private static string FormatValue(object v)
        {
            if (v == null) return null;
            switch (v)
            {
                case string s: return string.IsNullOrWhiteSpace(s) ? null : Truncate(s.Replace("\n", " "), 80);
                case bool b: return b ? "true" : "false";
                case sbyte or byte or short or ushort or int or uint or long or ulong: return v.ToString();
                case float f: return f.ToString("0.##", CultureInfo.InvariantCulture);
                case double d: return d.ToString("0.##", CultureInfo.InvariantCulture);
                case decimal m: return m.ToString("0.##", CultureInfo.InvariantCulture);
                case Type ty: return ty.Name;
                case Vector3 v3: return $"({v3.X:0.#},{v3.Y:0.#},{v3.Z:0.#})";
                case Vector3i v3i: return $"({v3i.X},{v3i.Y},{v3i.Z})";
                case Enum e: return e.ToString();
            }
            var typeName = v.GetType().Name;
            // Ignorer gros objets / collections
            if (v is IEnumerable && !(v is string)) return typeName + "[...]";
            var str = v.ToString();
            if (str == null || str == typeName || str.StartsWith("Eco.")) return typeName;
            return Truncate(str.Replace("\n", " "), 80);
        }

        private static (double? X, double? Y, double? Z) ExtractXYZ(object posObj)
        {
            if (posObj == null) return (null, null, null);
            if (posObj is Vector3 v3) return (v3.X, v3.Y, v3.Z);
            if (posObj is Vector3i v3i) return (v3i.X, v3i.Y, v3i.Z);

            // Fallback: toutes les coordonnees par reflection (X/Y/Z en prop OU field,
            // public OU interne). Convertit n'importe quel type numerique en double.
            var t = posObj.GetType();
            double? rx = ReadCoord(posObj, t, "X");
            double? ry = ReadCoord(posObj, t, "Y");
            double? rz = ReadCoord(posObj, t, "Z");
            if (rx.HasValue || ry.HasValue || rz.HasValue) return (rx, ry, rz);

            // Certains types Eco (WrappedWorldPosition3i, PlotPos...) ont un champ
            // "Pos" ou "Position" interne qu'on deballe d'un cran.
            foreach (var name in new[] { "Pos", "Position", "Value", "WorldPos" })
            {
                try
                {
                    var flags = BindingFlags.Public | BindingFlags.Instance | BindingFlags.NonPublic | BindingFlags.FlattenHierarchy;
                    var p = t.GetProperty(name, flags);
                    var inner = p?.GetValue(posObj) ?? t.GetField(name, flags)?.GetValue(posObj);
                    if (inner != null && !ReferenceEquals(inner, posObj))
                    {
                        var r = ExtractXYZ(inner);
                        if (r.X.HasValue || r.Y.HasValue || r.Z.HasValue) return r;
                    }
                }
                catch { }
            }

            return (null, null, null);
        }

        private static double? ReadCoord(object instance, Type t, string name)
        {
            var flags = BindingFlags.Public | BindingFlags.Instance | BindingFlags.NonPublic | BindingFlags.FlattenHierarchy;
            try
            {
                var p = t.GetProperty(name, flags);
                if (p != null && p.GetIndexParameters().Length == 0)
                {
                    var v = p.GetValue(instance);
                    if (v != null) return Convert.ToDouble(v, CultureInfo.InvariantCulture);
                }
                var f = t.GetField(name, flags);
                if (f != null)
                {
                    var v = f.GetValue(instance);
                    if (v != null) return Convert.ToDouble(v, CultureInfo.InvariantCulture);
                }
            }
            catch { }
            return null;
        }

        private static object GetFirstMember(Type t, object instance, params string[] names)
        {
            var flags = BindingFlags.Public | BindingFlags.Instance | BindingFlags.FlattenHierarchy;
            foreach (var name in names)
            {
                try
                {
                    var prop = t.GetProperty(name, flags);
                    if (prop != null && prop.GetIndexParameters().Length == 0)
                    {
                        var v = prop.GetValue(instance);
                        if (v != null) return v;
                    }
                    var field = t.GetField(name, flags);
                    if (field != null)
                    {
                        var v = field.GetValue(instance);
                        if (v != null) return v;
                    }
                }
                catch { }
            }
            return null;
        }

        private static string Truncate(string s, int max) =>
            string.IsNullOrEmpty(s) || s.Length <= max ? s : s.Substring(0, max);

        // --------------- Registration ---------------

        private static AuditActionListener current;

        public static void Register()
        {
            if (current != null) return;
            current = new AuditActionListener();
            ToggleInListeners(true);
        }

        public static void Unregister()
        {
            if (current == null) return;
            ToggleInListeners(false);
            current = null;
        }

        private static void ToggleInListeners(bool add)
        {
            try
            {
                var field = typeof(ActionUtil).GetField("Listeners", BindingFlags.Public | BindingFlags.Static | BindingFlags.FlattenHierarchy);
                if (field == null) return;
                var listeners = field.GetValue(null);
                if (listeners == null) return;

                var method = listeners.GetType().GetMethod(add ? "Add" : "Remove", new[] { typeof(IGameActionAware) })
                             ?? listeners.GetType().GetMethod(add ? "Add" : "Remove");
                if (method != null)
                {
                    method.Invoke(listeners, new object[] { current });
                }
                else if (listeners is ICollection<IGameActionAware> typed)
                {
                    if (add) typed.Add(current); else typed.Remove(current);
                }
                else if (listeners is IList list)
                {
                    if (add) list.Add(current); else list.Remove(current);
                }
            }
            catch { }
        }
    }
}
