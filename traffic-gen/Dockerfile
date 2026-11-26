FROM alpine:3.20
RUN apk add --no-cache curl
COPY gen.sh /usr/local/bin/gen.sh
RUN chmod +x /usr/local/bin/gen.sh
CMD ["/usr/local/bin/gen.sh"]
