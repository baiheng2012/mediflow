# ---------- 阶段 1：构建 ----------
FROM maven:3.9-eclipse-temurin-17 AS build
ARG SERVICE
WORKDIR /app
# 先只复制 pom，单独下载依赖；这一层在 pom 不变时会被缓存，之后改代码重新构建很快
COPY services/${SERVICE}/pom.xml .
RUN mvn -B -ntp dependency:go-offline
COPY services/${SERVICE}/src ./src
RUN mvn -B -ntp package -DskipTests

# ---------- 阶段 2：运行（只有 JRE） ----------
FROM eclipse-temurin:17-jre
ARG SERVICE
# 不用 root 运行
RUN useradd -r -u 1001 app
WORKDIR /app
COPY --from=build /app/target/*.jar app.jar
USER app
# 限制堆内存占用，避免 7 个 JVM 同时吃光内存
ENV JAVA_TOOL_OPTIONS="-Xmx384m"
ENTRYPOINT ["java", "-jar", "app.jar"]