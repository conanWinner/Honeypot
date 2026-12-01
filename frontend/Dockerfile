# Web entry for the demo screen. The page itself is served by the API (/demo);
# nginx gives it the public port and proxies /api so both share one origin.
FROM nginx:1.27-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
EXPOSE 80
