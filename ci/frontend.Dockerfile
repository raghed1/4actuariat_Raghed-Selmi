FROM nginx:1.30-alpine3.24
RUN apk upgrade --no-cache
COPY default.conf /etc/nginx/conf.d/default.conf
COPY dist/frontend/browser/ /usr/share/nginx/html/
