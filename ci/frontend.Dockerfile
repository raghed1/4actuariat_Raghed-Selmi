FROM nginx:1.30-alpine3.24
RUN apk upgrade --no-cache \
    && apk add --no-cache 'busybox>=1.37.0-r35' 'busybox-binsh>=1.37.0-r35' 'ssl_client>=1.37.0-r35'
COPY default.conf /etc/nginx/conf.d/default.conf
COPY dist/frontend/browser/ /usr/share/nginx/html/
