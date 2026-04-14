using Microsoft.AspNetCore.Mvc.Filters;

namespace EcoAuditMod.Api
{
    public class CorsFilter : IActionFilter
    {
        public void OnActionExecuting(ActionExecutingContext context)
        {
            if (context.HttpContext.Request.Method == "OPTIONS")
            {
                var resp = context.HttpContext.Response;
                resp.Headers["Access-Control-Allow-Origin"] = "*";
                resp.Headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, DELETE, OPTIONS";
                resp.Headers["Access-Control-Allow-Headers"] = "Content-Type, Authorization";
                resp.StatusCode = 204;
                context.Result = new Microsoft.AspNetCore.Mvc.EmptyResult();
            }
        }

        public void OnActionExecuted(ActionExecutedContext context)
        {
            context.HttpContext.Response.Headers["Access-Control-Allow-Origin"] = "*";
            context.HttpContext.Response.Headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, DELETE, OPTIONS";
            context.HttpContext.Response.Headers["Access-Control-Allow-Headers"] = "Content-Type, Authorization";
        }
    }
}
