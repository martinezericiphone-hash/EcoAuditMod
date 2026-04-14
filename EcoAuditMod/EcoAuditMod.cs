using Eco.Core.Plugins.Interfaces;
using Eco.Core.Utils;
using Eco.Shared.Localization;
using EcoAuditMod.Events;
using EcoAuditMod.Storage;

namespace EcoAuditMod
{
    [LocDisplayName("Eco Audit Mod")]
    [LocDescription("Journalise tous les evenements serveur (connexions, minage, ramassage, chat) dans une base LiteDB et expose une API REST pour l'outil d'enquete.")]
    public class EcoAuditPlugin : IModKitPlugin, IInitializablePlugin, IShutdownablePlugin
    {
        public string GetStatus() => AuditStore.Instance.GetStatus();
        public string GetCategory() => Localizer.DoStr("EcoAudit");

        public void Initialize(TimedTask timer)
        {
            AuditStore.Instance.Start();
            EventHooks.Register();
        }

        public System.Threading.Tasks.Task ShutdownAsync()
        {
            EventHooks.Unregister();
            AuditStore.Instance.Stop();
            return System.Threading.Tasks.Task.CompletedTask;
        }
    }
}
