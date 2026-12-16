/*
 * Licensed under the Apache License, Version 2.0 (the "License");
 * you may not use this file except in compliance with the License.
 * You may obtain a copy of the License at
 *
 *      http://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 * See the License for the specific language governing permissions and
 * limitations under the License.
 */

package com.alibaba.nacos;

import com.alibaba.nacos.common.spi.NacosServiceLoader;
import com.alibaba.nacos.core.remote.grpc.interceptor.NacosGrpcServerInterceptor;
import com.alibaba.nacos.core.remote.grpc.interceptor.NacosGrpcServerInterceptorServiceLoader;
import com.alibaba.nacos.plugin.auth.spi.server.AuthPluginService;
import org.springframework.boot.autoconfigure.AutoConfiguration;
import org.springframework.boot.context.annotation.ImportCandidates;

import java.io.IOException;
import java.util.Collections;
import java.util.List;
import java.util.stream.Collectors;

/**
 * Checks the external AK/SK plugin before Nacos opens any listeners.
 */
public final class AkskNacos {

    private static final String PLUGIN = "io.github.yangclove.nacos.aksk.";

    private static final String AUTH_PROVIDER = PLUGIN + "auth.NacosAuthWithAkskPlugin";

    private static final String SDK_INTERCEPTOR = PLUGIN + "grpc.SdkRequestContext";

    private static final String CONFIGURATION = PLUGIN + "bootstrap.AkskPluginConfiguration";

    private AkskNacos() {
    }

    /**
     * Start the normal server only after every required plugin entry point is available.
     *
     * @param args server arguments, or --check-aksk-plugin for the packaging test
     * @throws IOException when the classpath cannot be inspected
     * @throws ClassNotFoundException when the plugin is incomplete
     */
    public static void main(String[] args) throws IOException, ClassNotFoundException {
        ClassLoader loader = Thread.currentThread().getContextClassLoader();
        checkClass(loader, AUTH_PROVIDER);
        checkClass(loader, SDK_INTERCEPTOR);
        checkClass(loader, CONFIGURATION);
        // A service name collision would otherwise silently select the last registered provider.
        List<String> providers = NacosServiceLoader.load(AuthPluginService.class).stream()
                .filter(service -> "nacos".equals(service.getAuthServiceName()))
                .map(service -> service.getClass().getName()).collect(Collectors.toList());
        if (!providers.equals(Collections.singletonList(AUTH_PROVIDER))) {
            throw new IllegalStateException("Expected one AK/SK provider for nacos, found " + providers);
        }
        boolean interceptorFound = NacosGrpcServerInterceptorServiceLoader.loadServerInterceptors(
                NacosGrpcServerInterceptor.SDK_INTERCEPTOR).stream()
                .anyMatch(interceptor -> SDK_INTERCEPTOR.equals(interceptor.getClass().getName()));
        if (!interceptorFound) {
            throw new IllegalStateException("Missing AK/SK SDK interceptor registration");
        }
        int registrations = 0;
        for (String candidate : ImportCandidates.load(AutoConfiguration.class, loader)) {
            if (CONFIGURATION.equals(candidate)) {
                registrations++;
            }
        }
        if (registrations != 1) {
            throw new IllegalStateException("Expected one AK/SK auto-configuration, found " + registrations);
        }
        if (args.length == 1 && "--check-aksk-plugin".equals(args[0])) {
            System.out.println("AK/SK plugin registration verified");
            return;
        }
        Nacos.main(args);
    }

    private static void checkClass(ClassLoader loader, String className) throws IOException, ClassNotFoundException {
        // ServiceLoader deduplicates identical class names even when two plugin JARs are installed.
        int copies = Collections.list(loader.getResources(className.replace('.', '/') + ".class")).size();
        if (copies != 1) {
            throw new IllegalStateException("Expected one copy of " + className + ", found " + copies);
        }
        Class.forName(className, false, loader);
    }
}
