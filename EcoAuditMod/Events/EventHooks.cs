using System;
using Eco.Gameplay.GameActions;
using Eco.Gameplay.Items;
using Eco.Gameplay.Objects;
using Eco.Gameplay.Players;
using Eco.Gameplay.Players.UserHelpers;
using Eco.Gameplay.Systems.Messaging.Chat;
using Eco.Shared.Math;
using Eco.Shared.Networking;
using Eco.World.Blocks;
using EcoAuditMod.Storage;

namespace EcoAuditMod.Events
{
    public static class EventHooks
    {
        private static Action<User> handlerJoin;
        private static Action<User> handlerLogin;
        private static Action<User> handlerLogout;
        private static Action<ChatMessage> handlerChat;
        private static Action<User, Vector3i, Block> handlerBlockMined;
        private static Action<User, INetObject, INetObject, GameActionPack> handlerPickupShared;
        private static Action<User, FoodItem, WorldObject> handlerFoodEaten;

        public static void Register()
        {
            handlerJoin = user =>
            {
                AuditStore.Instance.Enqueue(new AuditEntry
                {
                    EventType = "user.join_first",
                    PlayerId = user?.Id,
                    PlayerName = user?.Name,
                });
            };
            UserManager.NewUserJoinedEvent.Add(handlerJoin);

            handlerLogin = user =>
            {
                AuditStore.Instance.Enqueue(new AuditEntry
                {
                    EventType = "user.login",
                    PlayerId = user?.Id,
                    PlayerName = user?.Name,
                });
                SubscribePickup(user);
            };
            UserManager.OnUserLoggedIn.Add(handlerLogin);

            handlerLogout = user =>
            {
                UnsubscribePickup(user);
                AuditStore.Instance.Enqueue(new AuditEntry
                {
                    EventType = "user.logout",
                    PlayerId = user?.Id,
                    PlayerName = user?.Name,
                });
            };
            UserManager.OnUserLoggedOut.Add(handlerLogout);

            handlerChat = msg =>
            {
                if (msg == null) return;
                var senderUser = msg.Sender as User;
                string channel = msg.Receiver?.GetType().Name;
                string receiverName = null;
                if (msg.Receiver is User ru) receiverName = ru.Name;
                AuditStore.Instance.Enqueue(new AuditEntry
                {
                    EventType = "chat.message",
                    PlayerId = senderUser?.Id,
                    PlayerName = senderUser != null ? senderUser.Name : (msg.Sender?.ToString()),
                    TargetType = channel,
                    TargetName = receiverName,
                    Extra = msg.Text,
                });
            };
            ChatManager.MessageSent.Add(handlerChat);

            handlerBlockMined = (user, pos, block) =>
            {
                var entry = new AuditEntry
                {
                    EventType = "block.mined",
                    PlayerId = user?.Id,
                    PlayerName = user?.Name,
                    TargetType = block?.GetType().Name,
                    X = pos.X,
                    Y = pos.Y,
                    Z = pos.Z,
                };
                TryFillTool(user, entry);
                AuditStore.Instance.Enqueue(entry);
            };
            UserEvents.BlockMinedEvent.Add(handlerBlockMined);

            handlerPickupShared = HandlePickup;
            foreach (var u in UserManager.OnlineUsers)
                SubscribePickup(u);

            handlerFoodEaten = (user, food, table) =>
            {
                var entry = new AuditEntry
                {
                    EventType = "food.eaten",
                    PlayerId = user?.Id,
                    PlayerName = user?.Name,
                    TargetType = food?.GetType().Name,
                    Tool = table?.GetType().Name,
                };
                try
                {
                    if (user != null)
                    {
                        var p = user.Position;
                        entry.X = p.X;
                        entry.Y = p.Y;
                        entry.Z = p.Z;
                    }
                }
                catch { }
                AuditStore.Instance.Enqueue(entry);
            };
            Stomach.GlobalFoodEatenEvent.Add(handlerFoodEaten);

            AuditActionListener.Register();
        }

        public static void Unregister()
        {
            try { if (handlerJoin != null) UserManager.NewUserJoinedEvent.Remove(handlerJoin); } catch { }
            try { if (handlerLogin != null) UserManager.OnUserLoggedIn.Remove(handlerLogin); } catch { }
            try { if (handlerLogout != null) UserManager.OnUserLoggedOut.Remove(handlerLogout); } catch { }
            try { if (handlerChat != null) ChatManager.MessageSent.Remove(handlerChat); } catch { }
            try { if (handlerBlockMined != null) UserEvents.BlockMinedEvent.Remove(handlerBlockMined); } catch { }
            try { if (handlerFoodEaten != null) Stomach.GlobalFoodEatenEvent.Remove(handlerFoodEaten); } catch { }

            AuditActionListener.Unregister();

            foreach (var u in UserManager.OnlineUsers)
                UnsubscribePickup(u);
        }

        private static void SubscribePickup(User user)
        {
            if (user == null || handlerPickupShared == null) return;
            try { user.OnPickupingObject.Add(handlerPickupShared); } catch { }
        }

        private static void UnsubscribePickup(User user)
        {
            if (user == null || handlerPickupShared == null) return;
            try { user.OnPickupingObject.Remove(handlerPickupShared); } catch { }
        }

        private static void HandlePickup(User user, INetObject target, INetObject tool, GameActionPack pack)
        {
            var entry = new AuditEntry
            {
                EventType = "item.pickup",
                PlayerId = user?.Id,
                PlayerName = user?.Name,
                TargetType = target?.GetType().Name,
                Tool = tool?.GetType().Name,
            };

            var repItem = target as IRepresentsItem;
            if (repItem != null && repItem.RepresentedItemType != null)
                entry.TargetName = repItem.RepresentedItemType.Name;

            try
            {
                if (user != null)
                {
                    var p = user.Position;
                    entry.X = p.X;
                    entry.Y = p.Y;
                    entry.Z = p.Z;
                }
            }
            catch { }

            AuditStore.Instance.Enqueue(entry);
        }

        private static void TryFillTool(User user, AuditEntry entry)
        {
            try
            {
                var carrying = user?.Carrying;
                if (carrying != null && !carrying.Empty() && carrying.Item != null)
                    entry.Tool = carrying.Item.GetType().Name;
            }
            catch { }
        }
    }
}
